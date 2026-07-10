"""Google Calendar + Outlook push webhook registration and handling."""

from __future__ import annotations

import asyncio
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import httpx
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decrypt_secret, encrypt_secret
from app.db.models import Calendar, CalendarProvider
from app.services.google_oauth import GOOGLE_SCOPES
from app.services.microsoft_oauth import refresh_microsoft_token
from app.workers.queue import enqueue_calendar_sync

GRAPH_BASE = "https://graph.microsoft.com/v1.0"


def webhook_public_base() -> str | None:
    base = (settings.api_url or "").rstrip("/")
    if not base or "localhost" in base or "127.0.0.1" in base:
        # Google/Graph require a publicly reachable HTTPS URL.
        return None
    return base


def _google_credentials(calendar: Calendar) -> Credentials:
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


def _register_google_watch_sync(calendar: Calendar, address: str) -> dict[str, Any]:
    credentials = _google_credentials(calendar)
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
    channel_id = str(uuid.uuid4())
    token = secrets.token_urlsafe(24)
    body = {
        "id": channel_id,
        "type": "web_hook",
        "address": address,
        "token": token,
        "params": {"ttl": str(7 * 24 * 60 * 60)},
    }
    response = (
        service.events()
        .watch(calendarId=calendar.external_calendar_id, body=body)
        .execute()
    )
    expiry_ms = response.get("expiration")
    expires_at = (
        datetime.fromtimestamp(int(expiry_ms) / 1000, tz=timezone.utc)
        if expiry_ms
        else datetime.now(timezone.utc) + timedelta(days=7)
    )
    return {
        "subscription_id": channel_id,
        "resource_id": response.get("resourceId"),
        "expires_at": expires_at,
        "client_state": token,
        "access_token": credentials.token,
    }


async def _outlook_access_token(db: AsyncSession, calendar: Calendar) -> str:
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
        await db.commit()
        return refreshed["access_token"]
    if not access_token:
        raise RuntimeError("Outlook calendar has no access token")
    return access_token


async def register_google_webhook(db: AsyncSession, calendar: Calendar) -> dict[str, Any]:
    base = webhook_public_base()
    if not base:
        return {"ok": False, "reason": "public_api_url_required"}
    if not calendar.access_token:
        return {"ok": False, "reason": "no_token"}

    address = f"{base}/api/v1/calendars/webhooks/google"
    try:
        data = await asyncio.to_thread(_register_google_watch_sync, calendar, address)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "watch_failed", "error": str(exc)[:300]}

    calendar.webhook_subscription_id = data["subscription_id"]
    calendar.webhook_resource_id = data.get("resource_id")
    calendar.webhook_expires_at = data["expires_at"]
    calendar.webhook_client_state = data["client_state"]
    if data.get("access_token"):
        calendar.access_token = encrypt_secret(data["access_token"])
    await db.commit()
    return {
        "ok": True,
        "provider": "google",
        "channelId": calendar.webhook_subscription_id,
        "expiresAt": calendar.webhook_expires_at.isoformat() if calendar.webhook_expires_at else None,
    }


async def register_outlook_webhook(db: AsyncSession, calendar: Calendar) -> dict[str, Any]:
    base = webhook_public_base()
    if not base:
        return {"ok": False, "reason": "public_api_url_required"}
    if not calendar.access_token:
        return {"ok": False, "reason": "no_token"}

    token = await _outlook_access_token(db, calendar)
    client_state = secrets.token_urlsafe(24)
    # Graph max subscription lifetime for calendar is ~4230 minutes (~3 days)
    expires = datetime.now(timezone.utc) + timedelta(hours=70)
    calendar_ref = quote(calendar.external_calendar_id, safe="")
    payload = {
        "changeType": "created,updated,deleted",
        "notificationUrl": f"{base}/api/v1/calendars/webhooks/outlook",
        "resource": f"/me/calendars/{calendar_ref}/events",
        "expirationDateTime": expires.strftime("%Y-%m-%dT%H:%M:%S.0000000Z"),
        "clientState": client_state,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        res = await client.post(
            f"{GRAPH_BASE}/subscriptions",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        if res.status_code >= 400:
            return {
                "ok": False,
                "reason": "subscription_failed",
                "error": res.text[:300],
            }
        body = res.json()

    calendar.webhook_subscription_id = body.get("id")
    calendar.webhook_resource_id = body.get("resource")
    calendar.webhook_client_state = client_state
    exp = body.get("expirationDateTime")
    if exp:
        calendar.webhook_expires_at = datetime.fromisoformat(exp.replace("Z", "+00:00"))
    else:
        calendar.webhook_expires_at = expires
    await db.commit()
    return {
        "ok": True,
        "provider": "outlook",
        "subscriptionId": calendar.webhook_subscription_id,
        "expiresAt": calendar.webhook_expires_at.isoformat() if calendar.webhook_expires_at else None,
    }


async def ensure_calendar_webhook(db: AsyncSession, calendar: Calendar) -> dict[str, Any]:
    if not calendar.sync_enabled:
        return {"ok": False, "reason": "sync_disabled"}
    now = datetime.now(timezone.utc)
    if (
        calendar.webhook_subscription_id
        and calendar.webhook_expires_at
        and calendar.webhook_expires_at > now + timedelta(hours=6)
    ):
        return {
            "ok": True,
            "skipped": True,
            "expiresAt": calendar.webhook_expires_at.isoformat(),
        }
    if calendar.provider == CalendarProvider.google:
        return await register_google_webhook(db, calendar)
    if calendar.provider == CalendarProvider.outlook:
        return await register_outlook_webhook(db, calendar)
    return {"ok": False, "reason": "unsupported_provider"}


async def handle_google_push(
    db: AsyncSession,
    *,
    channel_id: str | None,
    resource_state: str | None,
    channel_token: str | None,
) -> dict[str, Any]:
    if not channel_id:
        return {"ok": False, "reason": "missing_channel"}
    result = await db.execute(
        select(Calendar).where(Calendar.webhook_subscription_id == channel_id)
    )
    calendar = result.scalar_one_or_none()
    if not calendar:
        return {"ok": True, "ignored": True, "reason": "unknown_channel"}
    if (
        calendar.webhook_client_state
        and channel_token
        and channel_token != calendar.webhook_client_state
    ):
        return {"ok": False, "reason": "bad_token"}
    if resource_state == "sync":
        return {"ok": True, "synced": True}
    await enqueue_calendar_sync(str(calendar.id))
    return {"ok": True, "queued": True, "calendarId": str(calendar.id)}


async def handle_outlook_notifications(
    db: AsyncSession, notifications: list[dict[str, Any]]
) -> dict[str, Any]:
    queued = 0
    for item in notifications:
        sub_id = item.get("subscriptionId")
        client_state = item.get("clientState")
        if not sub_id:
            continue
        result = await db.execute(
            select(Calendar).where(Calendar.webhook_subscription_id == sub_id)
        )
        calendar = result.scalar_one_or_none()
        if not calendar:
            continue
        if (
            calendar.webhook_client_state
            and client_state
            and client_state != calendar.webhook_client_state
        ):
            continue
        await enqueue_calendar_sync(str(calendar.id))
        queued += 1
    return {"ok": True, "queued": queued}


async def renew_expiring_webhooks(db: AsyncSession) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) + timedelta(hours=12)
    result = await db.execute(
        select(Calendar).where(
            Calendar.sync_enabled.is_(True),
            Calendar.access_token.is_not(None),
            Calendar.provider.in_([CalendarProvider.google, CalendarProvider.outlook]),
        )
    )
    renewed = 0
    failed = 0
    for calendar in result.scalars().all():
        if calendar.webhook_expires_at and calendar.webhook_expires_at > cutoff:
            continue
        out = await ensure_calendar_webhook(db, calendar)
        if out.get("ok") and not out.get("skipped"):
            renewed += 1
        elif not out.get("ok") and out.get("reason") != "public_api_url_required":
            failed += 1
    return {"renewed": renewed, "failed": failed}
