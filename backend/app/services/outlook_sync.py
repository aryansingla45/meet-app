import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import decrypt_secret, encrypt_secret
from app.db.models import Calendar, CalendarProvider, Event
from app.services.microsoft_oauth import refresh_microsoft_token

GRAPH_BASE = "https://graph.microsoft.com/v1.0"


def _parse_graph_time(value: dict[str, Any]) -> datetime:
    raw = (value or {}).get("dateTime")
    if not raw:
        raise ValueError("Missing Microsoft Graph event time")
    tz_name = (value or {}).get("timeZone") or "UTC"
    try:
        tzinfo = ZoneInfo(tz_name)
    except Exception:
        tzinfo = timezone.utc
    raw = raw.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tzinfo)
    return parsed


def _attendees(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    attendees: list[dict[str, Any]] = []
    for item in items or []:
        email = ((item.get("emailAddress") or {}).get("address") or "").lower()
        if not email:
            continue
        attendees.append(
            {
                "email": email,
                "name": (item.get("emailAddress") or {}).get("name"),
                "responseStatus": (item.get("status") or {}).get("response"),
                "type": item.get("type"),
            }
        )
    return attendees


async def _token(calendar: Calendar) -> str:
    access_token = decrypt_secret(calendar.access_token) if calendar.access_token else None
    refresh_token = decrypt_secret(calendar.refresh_token) if calendar.refresh_token else None
    if calendar.token_expiry and calendar.token_expiry <= datetime.now(timezone.utc) and refresh_token:
        refreshed = await asyncio.to_thread(refresh_microsoft_token, refresh_token)
        calendar.access_token = encrypt_secret(refreshed["access_token"])
        if refreshed.get("refresh_token"):
            calendar.refresh_token = encrypt_secret(refreshed["refresh_token"])
        calendar.token_expiry = datetime.now(timezone.utc) + timedelta(
            seconds=int(refreshed.get("expires_in", 3600))
        )
        return refreshed["access_token"]
    if not access_token:
        raise AppError(400, "calendar_token_missing", "Outlook calendar has no access token")
    return access_token


async def _fetch_delta(calendar: Calendar, access_token: str) -> tuple[list[dict[str, Any]], str | None]:
    if calendar.sync_state:
        url = calendar.sync_state
    else:
        calendar_ref = quote(calendar.external_calendar_id, safe="")
        url = f"{GRAPH_BASE}/me/calendars/{calendar_ref}/events/delta?$top=50"

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Prefer": 'outlook.timezone="UTC"',
    }
    events: list[dict[str, Any]] = []
    delta_link: str | None = None

    async with httpx.AsyncClient(timeout=30) as client:
        while url:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            payload = response.json()
            events.extend(payload.get("value", []))
            url = payload.get("@odata.nextLink")
            delta_link = payload.get("@odata.deltaLink") or delta_link
    return events, delta_link


async def _local_event(db: AsyncSession, calendar_id: Any, external_event_id: str) -> Event | None:
    result = await db.execute(
        select(Event).where(
            Event.calendar_id == calendar_id,
            Event.external_event_id == external_event_id,
        )
    )
    return result.scalar_one_or_none()


async def sync_outlook_calendar(db: AsyncSession, calendar_id: Any) -> dict[str, int]:
    result = await db.execute(
        select(Calendar).where(
            Calendar.id == calendar_id,
            Calendar.provider == CalendarProvider.outlook,
        )
    )
    calendar = result.scalar_one_or_none()
    if not calendar:
        raise AppError(404, "calendar_not_found", "Outlook calendar not found")

    access_token = await _token(calendar)
    events, delta_link = await _fetch_delta(calendar, access_token)
    counts = {"upserted": 0, "deleted": 0}

    for item in events:
        external_id = item.get("id")
        if not external_id:
            continue
        event = await _local_event(db, calendar.id, external_id)
        if item.get("@removed"):
            if event:
                await db.delete(event)
                counts["deleted"] += 1
            continue

        if not event:
            event = Event(calendar_id=calendar.id, external_event_id=external_id, title="Untitled")
            db.add(event)

        event.title = item.get("subject") or "Untitled"
        event.description = (item.get("body") or {}).get("content")
        event.start_time = _parse_graph_time(item.get("start") or {})
        event.end_time = _parse_graph_time(item.get("end") or {})
        event.is_all_day = bool(item.get("isAllDay", False))
        event.location = (item.get("location") or {}).get("displayName")
        event.attendees_json = _attendees(item.get("attendees"))
        event.organizer = ((item.get("organizer") or {}).get("emailAddress") or {}).get("address")
        # Graph recurrence → simplified RRULE when present
        recurrence = item.get("recurrence") or {}
        pattern = recurrence.get("pattern") or {}
        if pattern.get("type"):
            freq_map = {
                "daily": "DAILY",
                "weekly": "WEEKLY",
                "absoluteMonthly": "MONTHLY",
                "relativeMonthly": "MONTHLY",
                "absoluteYearly": "YEARLY",
                "relativeYearly": "YEARLY",
            }
            freq = freq_map.get(pattern.get("type"))
            if freq:
                interval = int(pattern.get("interval") or 1)
                event.rrule = f"RRULE:FREQ={freq};INTERVAL={interval}"
        event.last_synced_at = datetime.now(timezone.utc)
        counts["upserted"] += 1

    calendar.sync_state = delta_link or calendar.sync_state
    calendar.last_synced_at = datetime.now(timezone.utc)
    await db.commit()
    from app.services.calendar_webhooks import ensure_calendar_webhook

    await ensure_calendar_webhook(db, calendar)
    return counts
