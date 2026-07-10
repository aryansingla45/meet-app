from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import SchedulingPreferences, User
from app.services.conflicts import find_conflicts_for_user


def _parse_clock(value: str | None, default: time) -> time:
    if not value:
        return default
    try:
        hour, minute = value.split(":", 1)
        return time(hour=int(hour), minute=int(minute[:2]))
    except Exception:
        return default


def _tz(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def _ceil_to_step(value: datetime, minutes: int = 15) -> datetime:
    discard = timedelta(
        minutes=value.minute % minutes,
        seconds=value.second,
        microseconds=value.microsecond,
    )
    value = value - discard
    if discard:
        value += timedelta(minutes=minutes)
    return value


async def _load_user(db: AsyncSession, user_id: Any) -> User:
    result = await db.execute(
        select(User)
        .options(selectinload(User.scheduling_preferences))
        .where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise ValueError("User not found")
    return user


def _allowed_day(pref: SchedulingPreferences | None, day: datetime) -> bool:
    if not pref or not pref.preferred_meeting_days:
        return day.weekday() < 5
    allowed = {int(value) for value in pref.preferred_meeting_days}
    if 0 in allowed:
        return day.weekday() in allowed
    return day.isoweekday() in allowed


async def propose_times(
    db: AsyncSession,
    user_id: Any,
    duration_minutes: int,
    earliest: datetime | None = None,
    latest: datetime | None = None,
    count: int = 3,
) -> list[dict[str, Any]]:
    user = await _load_user(db, user_id)
    pref = user.scheduling_preferences
    user_tz = _tz(user.timezone)
    now = datetime.now(user_tz)

    earliest_local = earliest.astimezone(user_tz) if earliest else now
    latest_local = latest.astimezone(user_tz) if latest else earliest_local + timedelta(days=7)
    cursor_day = earliest_local.replace(hour=0, minute=0, second=0, microsecond=0)

    work_start = _parse_clock(user.work_hours_start, time(9, 0))
    work_end = _parse_clock(
        pref.no_meeting_after_time if pref else user.work_hours_end,
        _parse_clock(user.work_hours_end, time(17, 0)),
    )
    lunch_start = _parse_clock(pref.lunch_time_start if pref else None, time(12, 0))
    lunch_end = _parse_clock(pref.lunch_time_end if pref else None, time(13, 0))
    gap = pref.min_meeting_gap_minutes if pref else 15
    duration = timedelta(minutes=max(duration_minutes, 1))
    step = timedelta(minutes=15)
    slots: list[dict[str, Any]] = []

    while cursor_day <= latest_local and len(slots) < count:
        if _allowed_day(pref, cursor_day):
            day_start = datetime.combine(cursor_day.date(), work_start, tzinfo=user_tz)
            day_end = datetime.combine(cursor_day.date(), work_end, tzinfo=user_tz)
            slot_start = _ceil_to_step(max(day_start, earliest_local), 15)

            while slot_start + duration <= day_end and slot_start <= latest_local:
                slot_end = slot_start + duration
                lunch_window_start = datetime.combine(cursor_day.date(), lunch_start, tzinfo=user_tz)
                lunch_window_end = datetime.combine(cursor_day.date(), lunch_end, tzinfo=user_tz)
                overlaps_lunch = slot_start < lunch_window_end and slot_end > lunch_window_start

                padded_start = slot_start - timedelta(minutes=gap)
                padded_end = slot_end + timedelta(minutes=gap)
                conflicts = await find_conflicts_for_user(
                    db, user_id, padded_start.astimezone(timezone.utc), padded_end.astimezone(timezone.utc)
                )

                if not conflicts and not overlaps_lunch:
                    days_out = max((slot_start.date() - now.date()).days, 0)
                    hour_distance = abs(slot_start.hour - 10) / 10
                    score = max(0.1, 1.0 - (days_out * 0.08) - (hour_distance * 0.1))
                    slots.append(
                        {
                            "startTime": slot_start.isoformat(),
                            "endTime": slot_end.isoformat(),
                            "score": round(score, 3),
                        }
                    )
                    if len(slots) >= count:
                        break

                slot_start += step

        cursor_day += timedelta(days=1)

    return slots
