"""Multi-attendee free/busy aggregation (local calendars + optional Graph/Google)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Calendar, Event, User
from app.services.recurrence import expand_event_occurrences


async def busy_blocks_for_user(
    db: AsyncSession,
    user_id: Any,
    start: datetime,
    end: datetime,
) -> list[dict[str, Any]]:
    result = await db.execute(
        select(Event)
        .join(Calendar, Event.calendar_id == Calendar.id)
        .options(selectinload(Event.calendar))
        .where(
            Calendar.user_id == user_id,
            Event.start_time < end,
            Event.end_time > start - (end - start),  # widen for rrule masters
        )
    )
    blocks: list[dict[str, Any]] = []
    for event in result.scalars().all():
        for occ_start, occ_end in expand_event_occurrences(event, start, end):
            blocks.append(
                {
                    "start": occ_start.isoformat(),
                    "end": occ_end.isoformat(),
                    "title": event.title,
                    "eventId": str(event.id),
                    "isFocusBlock": event.is_focus_block,
                }
            )
    blocks.sort(key=lambda b: b["start"])
    return blocks


async def freebusy_for_emails(
    db: AsyncSession,
    *,
    organizer_id: Any,
    emails: list[str],
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Aggregate busy times for organizer + attendees who have Meet accounts."""
    normalized = sorted({e.strip().lower() for e in emails if e and "@" in e})
    people: dict[str, list[dict[str, Any]]] = {}

    org = (
        await db.execute(select(User).where(User.id == organizer_id))
    ).scalar_one_or_none()
    if org:
        people[org.email.lower()] = await busy_blocks_for_user(db, org.id, start, end)

    for email in normalized:
        if email in people:
            continue
        user = (
            await db.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()
        if user:
            people[email] = await busy_blocks_for_user(db, user.id, start, end)
        else:
            people[email] = []  # external — no local calendar; caller may enrich later

    # Merge all busy intervals
    merged: list[dict[str, Any]] = []
    for email, blocks in people.items():
        for b in blocks:
            merged.append({**b, "email": email})
    merged.sort(key=lambda b: b["start"])

    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "attendees": people,
        "mergedBusy": merged,
        "note": "External attendees without Meet accounts show empty busy lists; connect their calendars or use provider freeBusy APIs later.",
    }
