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


def _in_dnd(pref: SchedulingPreferences | None, slot_start: datetime, slot_end: datetime) -> bool:
    """do_not_disturb_hours: list of {"start":"HH:MM","end":"HH:MM"} or ["22:00-07:00"]."""
    if not pref or not pref.do_not_disturb_hours:
        return False
    for item in pref.do_not_disturb_hours:
        start_s: str | None = None
        end_s: str | None = None
        if isinstance(item, dict):
            start_s = item.get("start") or item.get("from")
            end_s = item.get("end") or item.get("to")
        elif isinstance(item, str) and "-" in item:
            start_s, end_s = item.split("-", 1)
        if not start_s or not end_s:
            continue
        dnd_start = datetime.combine(
            slot_start.date(), _parse_clock(start_s.strip(), time(22, 0)), tzinfo=slot_start.tzinfo
        )
        dnd_end = datetime.combine(
            slot_start.date(), _parse_clock(end_s.strip(), time(7, 0)), tzinfo=slot_start.tzinfo
        )
        if dnd_end <= dnd_start:
            # overnight window
            if slot_start < dnd_end or slot_end > dnd_start:
                return True
        elif slot_start < dnd_end and slot_end > dnd_start:
            return True
    return False


async def _meetings_on_day(
    db: AsyncSession, user_id: Any, day: datetime, user_tz: ZoneInfo
) -> int:
    day_start = datetime.combine(day.date(), time(0, 0), tzinfo=user_tz).astimezone(timezone.utc)
    day_end = day_start + timedelta(days=1)
    conflicts = await find_conflicts_for_user(db, user_id, day_start, day_end)
    return len([c for c in conflicts if not c.is_focus_block])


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
    travel = pref.travel_buffer_minutes if pref else 0
    max_per_day = pref.max_meetings_per_day if pref else 8
    pad = gap + max(travel, 0)
    duration = timedelta(minutes=max(duration_minutes, 1))
    step = timedelta(minutes=15)
    slots: list[dict[str, Any]] = []
    day_counts: dict[str, int] = {}

    while cursor_day <= latest_local and len(slots) < count:
        if _allowed_day(pref, cursor_day):
            day_key = cursor_day.date().isoformat()
            if day_key not in day_counts:
                day_counts[day_key] = await _meetings_on_day(db, user_id, cursor_day, user_tz)
            if day_counts[day_key] >= max_per_day:
                cursor_day += timedelta(days=1)
                continue

            day_start = datetime.combine(cursor_day.date(), work_start, tzinfo=user_tz)
            day_end = datetime.combine(cursor_day.date(), work_end, tzinfo=user_tz)
            slot_start = _ceil_to_step(max(day_start, earliest_local), 15)

            while slot_start + duration <= day_end and slot_start <= latest_local:
                slot_end = slot_start + duration
                lunch_window_start = datetime.combine(cursor_day.date(), lunch_start, tzinfo=user_tz)
                lunch_window_end = datetime.combine(cursor_day.date(), lunch_end, tzinfo=user_tz)
                overlaps_lunch = slot_start < lunch_window_end and slot_end > lunch_window_start
                in_dnd = _in_dnd(pref, slot_start, slot_end)

                padded_start = slot_start - timedelta(minutes=pad)
                padded_end = slot_end + timedelta(minutes=pad)
                conflicts = await find_conflicts_for_user(
                    db,
                    user_id,
                    padded_start.astimezone(timezone.utc),
                    padded_end.astimezone(timezone.utc),
                )

                if not conflicts and not overlaps_lunch and not in_dnd:
                    if day_counts[day_key] >= max_per_day:
                        break
                    days_out = max((slot_start.date() - now.date()).days, 0)
                    hour_distance = abs(slot_start.hour - 10) / 10
                    load_penalty = day_counts[day_key] / max(max_per_day, 1) * 0.15
                    score = max(
                        0.1,
                        1.0 - (days_out * 0.08) - (hour_distance * 0.1) - load_penalty,
                    )
                    slots.append(
                        {
                            "startTime": slot_start.isoformat(),
                            "endTime": slot_end.isoformat(),
                            "score": round(score, 3),
                            "reasons": [
                                r
                                for r in [
                                    "within_work_hours",
                                    "outside_lunch",
                                    "outside_dnd" if pref and pref.do_not_disturb_hours else None,
                                    f"travel_buffer_{travel}m" if travel else None,
                                    f"day_load_{day_counts[day_key]}/{max_per_day}",
                                ]
                                if r
                            ],
                        }
                    )
                    day_counts[day_key] += 1
                    if len(slots) >= count:
                        break

                slot_start += step

        cursor_day += timedelta(days=1)

    slots.sort(key=lambda s: (-s["score"], s["startTime"]))
    return slots
