from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError
from app.db.models import AuditLog, AttendeeResponseStatus, Calendar, Event, EventAttendee
from app.services.conflicts import find_conflicts_for_user
from app.services.serializers import serialize_event


def _payload_value(payload: Any, key: str, default: Any = None) -> Any:
    if isinstance(payload, dict):
        return payload.get(key, default)
    return getattr(payload, key, default)


async def _get_event_for_user(db: AsyncSession, user_id: Any, event_id: Any) -> Event:
    result = await db.execute(
        select(Event)
        .join(Calendar, Event.calendar_id == Calendar.id)
        .options(selectinload(Event.calendar))
        .where(Event.id == event_id, Calendar.user_id == user_id)
    )
    event = result.scalar_one_or_none()
    if not event:
        raise AppError(404, "event_not_found", "Event not found")
    return event


async def _primary_calendar(db: AsyncSession, user_id: Any) -> Calendar:
    result = await db.execute(
        select(Calendar)
        .where(Calendar.user_id == user_id, Calendar.is_primary.is_(True))
        .order_by(Calendar.created_at.asc())
    )
    calendar = result.scalar_one_or_none()
    if calendar:
        return calendar

    result = await db.execute(
        select(Calendar).where(Calendar.user_id == user_id).order_by(Calendar.created_at.asc())
    )
    calendar = result.scalar_one_or_none()
    if calendar:
        return calendar

    from app.db.models import CalendarProvider

    calendar = Calendar(
        user_id=user_id,
        provider=CalendarProvider.google,
        external_calendar_id=f"local-{user_id}",
        name="Local Calendar",
        is_primary=True,
        sync_enabled=False,
    )
    db.add(calendar)
    await db.flush()
    return calendar


async def list_events(
    db: AsyncSession,
    user_id: Any,
    start: datetime | None = None,
    end: datetime | None = None,
    calendar_id: Any | None = None,
) -> list[dict[str, Any]]:
    query = (
        select(Event)
        .join(Calendar, Event.calendar_id == Calendar.id)
        .where(Calendar.user_id == user_id)
        .order_by(Event.start_time.asc())
    )
    if calendar_id is not None:
        query = query.where(Event.calendar_id == calendar_id)
    if start is not None:
        query = query.where(Event.end_time >= start)
    if end is not None:
        query = query.where(Event.start_time <= end)

    result = await db.execute(query)
    return [serialize_event(event) for event in result.scalars().all()]


async def _sync_attendees(db: AsyncSession, event: Event, attendees: list[Any]) -> None:
    await db.execute(delete(EventAttendee).where(EventAttendee.event_id == event.id))
    normalized: list[dict[str, Any]] = []
    for attendee in attendees or []:
        if isinstance(attendee, str):
            data = {"email": attendee}
        else:
            data = dict(attendee)
        email = data.get("email") or data.get("attendeeEmail")
        if not email:
            continue
        normalized.append(data)
        db.add(
            EventAttendee(
                event_id=event.id,
                attendee_email=email,
                response_status=AttendeeResponseStatus(
                    data.get("responseStatus", "no_response")
                )
                if data.get("responseStatus", "no_response")
                in AttendeeResponseStatus._value2member_map_
                else AttendeeResponseStatus.no_response,
                is_organizer=bool(data.get("isOrganizer", False)),
                is_optional=bool(data.get("isOptional", False)),
                free_busy_status=data.get("freeBusyStatus"),
            )
        )
    event.attendees_json = normalized


async def create_event(
    db: AsyncSession,
    user_id: Any,
    payload: Any,
    create_audit_log: bool = True,
) -> dict[str, Any]:
    calendar_id = _payload_value(payload, "calendarId")
    if calendar_id:
        result = await db.execute(
            select(Calendar).where(Calendar.id == calendar_id, Calendar.user_id == user_id)
        )
        calendar = result.scalar_one_or_none()
        if not calendar:
            raise AppError(404, "calendar_not_found", "Calendar not found")
    else:
        calendar = await _primary_calendar(db, user_id)

    start_time = _payload_value(payload, "startTime")
    end_time = _payload_value(payload, "endTime")
    if not start_time or not end_time or start_time >= end_time:
        raise AppError(400, "invalid_event_time", "Event startTime must be before endTime")

    conflicts = await find_conflicts_for_user(db, user_id, start_time, end_time)

    event = Event(
        calendar_id=calendar.id,
        title=_payload_value(payload, "title"),
        description=_payload_value(payload, "description"),
        start_time=start_time,
        end_time=end_time,
        is_all_day=bool(_payload_value(payload, "isAllDay", False)),
        location=_payload_value(payload, "location"),
        attendees_json=[],
        created_by_ai=bool(_payload_value(payload, "createdByAi", False)),
        is_focus_block=bool(_payload_value(payload, "isFocusBlock", False)),
    )
    db.add(event)
    await db.flush()
    await _sync_attendees(db, event, _payload_value(payload, "attendees", []))

    if create_audit_log:
        db.add(
            AuditLog(
                user_id=user_id,
                action="create",
                resource_type="event",
                resource_id=str(event.id),
                changes_json=serialize_event(event),
            )
        )

    await db.commit()
    await db.refresh(event)
    return {
        "event": serialize_event(event),
        "conflicts": [serialize_event(c) for c in conflicts],
    }


async def update_event(
    db: AsyncSession,
    user_id: Any,
    event_id: Any,
    payload: Any,
    create_audit_log: bool = True,
) -> dict[str, Any]:
    event = await _get_event_for_user(db, user_id, event_id)
    start_time = _payload_value(payload, "startTime", event.start_time)
    end_time = _payload_value(payload, "endTime", event.end_time)
    if start_time >= end_time:
        raise AppError(400, "invalid_event_time", "Event startTime must be before endTime")

    if start_time != event.start_time or end_time != event.end_time:
        conflicts = await find_conflicts_for_user(db, user_id, start_time, end_time, event.id)
        if conflicts:
            raise AppError(
                409,
                "event_conflict",
                "Event overlaps an existing event",
                {"conflicts": [serialize_event(item) for item in conflicts]},
            )

    for api_key, attr in (
        ("title", "title"),
        ("description", "description"),
        ("startTime", "start_time"),
        ("endTime", "end_time"),
        ("location", "location"),
        ("isFocusBlock", "is_focus_block"),
    ):
        value = _payload_value(payload, api_key, None)
        if value is not None:
            setattr(event, attr, value)

    attendees = _payload_value(payload, "attendees", None)
    if attendees is not None:
        await _sync_attendees(db, event, attendees)

    if create_audit_log:
        db.add(
            AuditLog(
                user_id=user_id,
                action="update",
                resource_type="event",
                resource_id=str(event.id),
                changes_json=serialize_event(event),
            )
        )

    await db.commit()
    await db.refresh(event)
    return serialize_event(event)


async def delete_event(
    db: AsyncSession,
    user_id: Any,
    event_id: Any,
    create_audit_log: bool = True,
) -> dict[str, Any]:
    event = await _get_event_for_user(db, user_id, event_id)
    serialized = serialize_event(event)
    if create_audit_log:
        db.add(
            AuditLog(
                user_id=user_id,
                action="delete",
                resource_type="event",
                resource_id=str(event.id),
                changes_json=serialized,
            )
        )
    await db.delete(event)
    await db.commit()
    return {"ok": True, "event": serialized}
