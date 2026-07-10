import asyncio
from datetime import datetime, timezone
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import decrypt_secret, encrypt_secret
from app.db.models import Calendar, CalendarProvider, Event
from app.services.google_oauth import GOOGLE_SCOPES


def _parse_google_time(value: dict[str, Any]) -> tuple[datetime, bool]:
    if "dateTime" in value:
        raw = value["dateTime"].replace("Z", "+00:00")
        return datetime.fromisoformat(raw), False
    raw_date = value.get("date")
    if raw_date:
        return datetime.fromisoformat(raw_date).replace(tzinfo=timezone.utc), True
    raise ValueError("Missing Google event time")


def _attendees(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [
        {
            "email": item.get("email"),
            "name": item.get("displayName"),
            "responseStatus": item.get("responseStatus"),
            "optional": item.get("optional", False),
            "organizer": item.get("organizer", False),
        }
        for item in items or []
        if item.get("email")
    ]


def _credentials(calendar: Calendar) -> Credentials:
    access_token = decrypt_secret(calendar.access_token) if calendar.access_token else None
    refresh_token = decrypt_secret(calendar.refresh_token) if calendar.refresh_token else None
    return Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id or None,
        client_secret=settings.google_client_secret or None,
        scopes=GOOGLE_SCOPES,
    )


def _list_google_events(calendar: Calendar) -> tuple[list[dict[str, Any]], str | None, str | None]:
    credentials = _credentials(calendar)
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())

    service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
    events: list[dict[str, Any]] = []
    page_token: str | None = None
    sync_token = calendar.sync_state
    next_sync_token: str | None = None

    while True:
        params: dict[str, Any] = {
            "calendarId": calendar.external_calendar_id,
            "singleEvents": True,
            "showDeleted": True,
            "maxResults": 2500,
        }
        if sync_token:
            params["syncToken"] = sync_token
        else:
            params["timeMin"] = datetime.now(timezone.utc).isoformat()
        if page_token:
            params["pageToken"] = page_token

        response = service.events().list(**params).execute()
        events.extend(response.get("items", []))
        page_token = response.get("nextPageToken")
        next_sync_token = response.get("nextSyncToken") or next_sync_token
        if not page_token:
            break

    refreshed_token = credentials.token if credentials.token else None
    return events, next_sync_token, refreshed_token


async def _local_event(db: AsyncSession, calendar_id: Any, external_event_id: str) -> Event | None:
    result = await db.execute(
        select(Event).where(
            Event.calendar_id == calendar_id,
            Event.external_event_id == external_event_id,
        )
    )
    return result.scalar_one_or_none()


async def sync_google_calendar(db: AsyncSession, calendar_id: Any) -> dict[str, int]:
    result = await db.execute(
        select(Calendar).where(
            Calendar.id == calendar_id,
            Calendar.provider == CalendarProvider.google,
        )
    )
    calendar = result.scalar_one_or_none()
    if not calendar:
        raise AppError(404, "calendar_not_found", "Google calendar not found")
    if not calendar.access_token:
        raise AppError(400, "calendar_token_missing", "Google calendar has no access token")

    try:
        events, next_sync_token, refreshed_access_token = await asyncio.to_thread(
            _list_google_events, calendar
        )
    except HttpError as exc:
        if exc.resp.status == 410:
            calendar.sync_state = None
            await db.commit()
            events, next_sync_token, refreshed_access_token = await asyncio.to_thread(
                _list_google_events, calendar
            )
        else:
            raise

    counts = {"upserted": 0, "deleted": 0}
    for item in events:
        external_id = item.get("id")
        if not external_id:
            continue
        event = await _local_event(db, calendar.id, external_id)
        if item.get("status") == "cancelled":
            if event:
                await db.delete(event)
                counts["deleted"] += 1
            continue

        start_time, is_all_day = _parse_google_time(item.get("start") or {})
        end_time, _ = _parse_google_time(item.get("end") or {})
        if not event:
            event = Event(calendar_id=calendar.id, external_event_id=external_id, title="Untitled")
            db.add(event)

        event.title = item.get("summary") or "Untitled"
        event.description = item.get("description")
        event.start_time = start_time
        event.end_time = end_time
        event.is_all_day = is_all_day
        event.location = item.get("location")
        event.attendees_json = _attendees(item.get("attendees"))
        event.organizer = (item.get("organizer") or {}).get("email")
        event.rrule = "\n".join(item.get("recurrence") or []) or None
        event.last_synced_at = datetime.now(timezone.utc)
        counts["upserted"] += 1

    if refreshed_access_token:
        calendar.access_token = encrypt_secret(refreshed_access_token)
    calendar.sync_state = next_sync_token or calendar.sync_state
    calendar.last_synced_at = datetime.now(timezone.utc)
    await db.commit()
    from app.services.calendar_webhooks import ensure_calendar_webhook

    await ensure_calendar_webhook(db, calendar)
    return counts
