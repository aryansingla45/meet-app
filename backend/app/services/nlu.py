import json
import re
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from anthropic import AsyncAnthropic

from app.core.config import settings

WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def _base_intent() -> dict[str, Any]:
    return {
        "intent": "unknown",
        "title": None,
        "attendees": [],
        "durationMinutes": None,
        "date": None,
        "time": None,
        "startTime": None,
        "endTime": None,
        "confidence": 0.5,
        "notes": None,
    }


def _timezone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def _parse_duration(text: str) -> int | None:
    lowered = text.lower()
    match = re.search(r"\b(\d+(?:\.\d+)?)\s*(hours?|hrs?|h)\b", lowered)
    if match:
        return int(float(match.group(1)) * 60)
    match = re.search(r"\b(\d+)\s*(minutes?|mins?|m)\b", lowered)
    if match:
        return int(match.group(1))
    match = re.search(r"\b(half an hour|half hour)\b", lowered)
    if match:
        return 30
    return None


def _parse_attendees(text: str) -> list[str]:
    emails = re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)
    seen: set[str] = set()
    attendees: list[str] = []
    for email in emails:
        normalized = email.lower()
        if normalized not in seen:
            attendees.append(normalized)
            seen.add(normalized)
    return attendees


def _next_weekday(now: datetime, target: int, force_next: bool) -> datetime:
    days = (target - now.weekday()) % 7
    if days == 0 and force_next:
        days = 7
    return now + timedelta(days=days)


def _parse_date(text: str, now: datetime) -> datetime | None:
    lowered = text.lower()
    if "day after tomorrow" in lowered:
        return now + timedelta(days=2)
    if "tomorrow" in lowered:
        return now + timedelta(days=1)
    if "today" in lowered:
        return now

    for name, weekday in WEEKDAYS.items():
        if re.search(rf"\bnext\s+{name}\b", lowered):
            return _next_weekday(now, weekday, True)
        if re.search(rf"\b{ name }\b", lowered):
            return _next_weekday(now, weekday, False)

    match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if match:
        try:
            parsed = datetime.fromisoformat(match.group(1))
            return parsed.replace(tzinfo=now.tzinfo)
        except ValueError:
            return None
    return None


def _parse_time(text: str) -> tuple[int, int] | None:
    lowered = text.lower()
    match = re.search(r"\b(?:at|@)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", lowered)
    if not match:
        match = re.search(r"\b(\d{1,2})(?::(\d{2}))\s*(am|pm)?\b", lowered)
    if not match:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    suffix = match.group(3)
    if suffix == "pm" and hour < 12:
        hour += 12
    elif suffix == "am" and hour == 12:
        hour = 0
    elif suffix is None and 1 <= hour <= 7:
        # Scheduling prompts that say "at 2" usually mean afternoon.
        hour += 12
    if hour > 23 or minute > 59:
        return None
    return hour, minute


def _guess_title(text: str) -> str | None:
    cleaned = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "", text)
    cleaned = re.sub(r"\b(tomorrow|today|day after tomorrow|next\s+\w+)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(at|@)\s*\d{1,2}(?::\d{2})?\s*(am|pm)?\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(for|lasting)\s+\d+(?:\.\d+)?\s*(hours?|hrs?|h|minutes?|mins?|m)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(schedule|book|set up|create|meeting|call|with|and)\b", "", cleaned, flags=re.I)
    cleaned = " ".join(cleaned.split())
    return cleaned[:120] or None


def _regex_fallback(text: str, timezone: str | None) -> dict[str, Any]:
    now = datetime.now(_timezone(timezone))
    duration = _parse_duration(text) or 30
    target_date = _parse_date(text, now)
    target_time = _parse_time(text)
    attendees = _parse_attendees(text)
    lowered = text.lower()

    intent = "unknown"
    if any(word in lowered for word in ("cancel", "delete", "remove")):
        intent = "cancel"
    elif any(word in lowered for word in ("reschedule", "move", "postpone")):
        intent = "reschedule"
    elif "focus" in lowered or "deep work" in lowered:
        intent = "focus_block"
    elif any(word in lowered for word in ("available", "availability", "free")):
        intent = "check_availability"
    elif any(word in lowered for word in ("schedule", "book", "meet", "meeting", "call", "sync")):
        intent = "schedule"

    result = _base_intent()
    result.update(
        {
            "intent": intent,
            "title": _guess_title(text),
            "attendees": attendees,
            "durationMinutes": duration,
            "confidence": 0.7 if intent != "unknown" else 0.45,
            "notes": text,
        }
    )

    if target_date:
        result["date"] = target_date.date().isoformat()
    if target_time:
        result["time"] = f"{target_time[0]:02d}:{target_time[1]:02d}"

    if target_date and target_time:
        start = target_date.replace(
            hour=target_time[0], minute=target_time[1], second=0, microsecond=0
        )
        end = start + timedelta(minutes=duration)
        result["startTime"] = start.isoformat()
        result["endTime"] = end.isoformat()

    return result


def _normalize_ai_payload(payload: dict[str, Any], text: str, timezone: str | None) -> dict[str, Any]:
    fallback = _regex_fallback(text, timezone)
    normalized = _base_intent()
    normalized.update(fallback)
    for key in normalized:
        if key in payload and payload[key] is not None:
            normalized[key] = payload[key]
    if "duration_minutes" in payload:
        normalized["durationMinutes"] = payload["duration_minutes"]
    if "start_time" in payload:
        normalized["startTime"] = payload["start_time"]
    if "end_time" in payload:
        normalized["endTime"] = payload["end_time"]
    return normalized


async def parse_scheduling_request(text: str, timezone: str | None = "UTC") -> dict[str, Any]:
    if not text.strip():
        return _base_intent()

    if not settings.anthropic_configured():
        return _regex_fallback(text, timezone)

    client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    prompt = (
        "Extract a scheduling intent as strict JSON with keys: intent, title, "
        "attendees, durationMinutes, date, time, startTime, endTime, confidence, notes. "
        "intent must be one of schedule, check_availability, reschedule, cancel, "
        "focus_block, unknown. Use ISO strings for startTime/endTime when known. "
        f"Timezone: {timezone or 'UTC'}. Text: {text}"
    )
    try:
        message = await client.messages.create(
            model="claude-3-5-haiku-latest",
            max_tokens=700,
            temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
        content = "".join(
            block.text for block in message.content if getattr(block, "type", None) == "text"
        )
        match = re.search(r"\{.*\}", content, flags=re.S)
        payload = json.loads(match.group(0) if match else content)
        if isinstance(payload, dict):
            return _normalize_ai_payload(payload, text, timezone)
    except Exception:
        pass
    return _regex_fallback(text, timezone)
