from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Calendar, Event


async def find_conflicts_for_user(
    db: AsyncSession,
    user_id: Any,
    start: datetime,
    end: datetime,
    exclude_event_id: Any | None = None,
) -> list[Event]:
    query = (
        select(Event)
        .join(Calendar, Event.calendar_id == Calendar.id)
        .options(selectinload(Event.calendar))
        .where(
            Calendar.user_id == user_id,
            Event.start_time < end,
            Event.end_time > start,
        )
        .order_by(Event.start_time.asc())
    )
    if exclude_event_id is not None:
        query = query.where(Event.id != exclude_event_id)

    result = await db.execute(query)
    return list(result.scalars().all())
