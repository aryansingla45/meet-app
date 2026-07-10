from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import EventCreate, EventUpdate
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import Event, User
from app.db.session import get_db
from app.services.conflicts import find_conflicts_for_user
from app.services.events import create_event, delete_event, list_events, update_event
from app.services.serializers import serialize_event

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/")
async def get_events(
    from_: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = None,
    calendarId: UUID | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    events = await list_events(
        db, user.id, start=from_, end=to, calendar_id=calendarId
    )
    return {"events": events}


@router.post("/", status_code=201)
async def post_event(
    body: EventCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await create_event(db, user.id, body)


@router.patch("/{event_id}")
async def patch_event(
    event_id: UUID,
    body: EventUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await update_event(db, user.id, event_id, body)


@router.delete("/{event_id}")
async def remove_event(
    event_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await delete_event(db, user.id, event_id)


@router.get("/{event_id}/conflicts")
async def event_conflicts(
    event_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Event)
        .join(Event.calendar)
        .where(Event.id == event_id)
    )
    event = result.scalar_one_or_none()
    if not event or str(event.calendar.user_id) != str(user.id):
        # reload with calendar
        from app.db.models import Calendar

        result = await db.execute(
            select(Event).where(Event.id == event_id)
        )
        event = result.scalar_one_or_none()
        if not event:
            raise AppError(404, "not_found", "Event not found")
        cal = (
            await db.execute(select(Calendar).where(Calendar.id == event.calendar_id))
        ).scalar_one()
        if str(cal.user_id) != str(user.id):
            raise AppError(404, "not_found", "Event not found")
    conflicts = await find_conflicts_for_user(
        db, user.id, event.start_time, event.end_time, exclude_event_id=event.id
    )
    return {"conflicts": [serialize_event(c) for c in conflicts]}


@router.post("/{event_id}/reschedule")
async def reschedule_event(
    event_id: UUID,
    body: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    start = body.get("startTime")
    end = body.get("endTime")
    if not start or not end:
        raise AppError(400, "validation_error", "startTime and endTime required")
    return await update_event(
        db,
        user.id,
        event_id,
        {"startTime": start, "endTime": end},
    )
