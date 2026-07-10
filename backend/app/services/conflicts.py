from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Calendar, Event
from app.services.recurrence import expand_event_occurrences


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


async def find_conflicts_for_user(
    db: AsyncSession,
    user_id: Any,
    start: datetime,
    end: datetime,
    exclude_event_id: Any | None = None,
) -> list[Event]:
    """Find events overlapping [start, end], expanding RRULE masters."""
    start = _aware(start)
    end = _aware(end)
    lookback = start - timedelta(days=370)
    query = (
        select(Event)
        .join(Calendar, Event.calendar_id == Calendar.id)
        .options(selectinload(Event.calendar))
        .where(
            Calendar.user_id == user_id,
            Event.start_time < end,
            or_(Event.end_time > lookback, Event.rrule.is_not(None)),
        )
        .order_by(Event.start_time.asc())
    )
    if exclude_event_id is not None:
        query = query.where(Event.id != exclude_event_id)

    result = await db.execute(query)
    conflicts: list[Event] = []
    for event in result.scalars().all():
        if event.rrule:
            if expand_event_occurrences(event, start, end):
                conflicts.append(event)
        else:
            ev_start = _aware(event.start_time)
            ev_end = _aware(event.end_time)
            if ev_start < end and ev_end > start:
                conflicts.append(event)
    return conflicts
