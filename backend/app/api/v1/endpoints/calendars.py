from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import Calendar, User
from app.db.session import get_db
from app.services import calendar_webhooks
from app.services.google_oauth import get_google_auth_url
from app.services.microsoft_oauth import get_microsoft_auth_url
from app.services.serializers import serialize_calendar
from app.workers.queue import enqueue_calendar_sync

router = APIRouter(prefix="/calendars", tags=["calendars"])


@router.get("/")
async def list_calendars(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Calendar)
        .where(Calendar.user_id == user.id)
        .order_by(Calendar.is_primary.desc(), Calendar.created_at.asc())
    )
    calendars = result.scalars().all()
    return {"calendars": [serialize_calendar(c) for c in calendars]}


@router.get("/email-status")
async def email_status(user: User = Depends(get_current_user)):
    return {
        "emailEnabled": settings.email_on(),
        "gmailSmtpConfigured": settings.gmail_smtp_configured(),
        "gmailApiMailboxConfigured": settings.gmail_api_mailbox_configured(),
        "postMeetingEmailAttendees": settings.post_meeting_email_attendees.lower() != "false",
        "webhookPublicUrlReady": bool(calendar_webhooks.webhook_public_base()),
        "hint": (
            "Post-meeting notes email uses Gmail API (connected Google account with gmail.send) "
            "or GMAIL_SENDER_EMAIL + GMAIL_APP_PASSWORD. No SendGrid/SES/SMS."
        ),
    }


@router.post("/connect/google")
async def connect_google(user: User = Depends(get_current_user)):
    if not settings.google_configured():
        raise AppError(503, "google_not_configured", "Google OAuth is not configured")
    return {"url": await get_google_auth_url("connect", user_id=str(user.id))}


@router.post("/connect/outlook")
async def connect_outlook(user: User = Depends(get_current_user)):
    if not settings.microsoft_configured():
        raise AppError(
            503, "microsoft_not_configured", "Microsoft OAuth is not configured"
        )
    return {"url": await get_microsoft_auth_url("connect", user_id=str(user.id))}


@router.post("/webhooks/google")
async def google_calendar_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_goog_channel_id: str | None = Header(default=None, alias="X-Goog-Channel-ID"),
    x_goog_resource_state: str | None = Header(
        default=None, alias="X-Goog-Resource-State"
    ),
    x_goog_channel_token: str | None = Header(default=None, alias="X-Goog-Channel-Token"),
):
    """Google Calendar push notification receiver."""
    _ = await request.body()  # drain body
    result = await calendar_webhooks.handle_google_push(
        db,
        channel_id=x_goog_channel_id,
        resource_state=x_goog_resource_state,
        channel_token=x_goog_channel_token,
    )
    return result


@router.post("/webhooks/outlook")
async def outlook_calendar_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Microsoft Graph subscription validation + change notifications."""
    validation = request.query_params.get("validationToken")
    if validation:
        return Response(content=validation, media_type="text/plain")

    body: dict[str, Any] = await request.json()
    notifications = body.get("value") or []
    if not isinstance(notifications, list):
        notifications = []
    return await calendar_webhooks.handle_outlook_notifications(db, notifications)


@router.post("/{calendar_id}/sync")
async def sync_calendar(
    calendar_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Calendar).where(Calendar.id == calendar_id, Calendar.user_id == user.id)
    )
    calendar = result.scalar_one_or_none()
    if not calendar:
        raise AppError(404, "not_found", "Calendar not found")
    if not calendar.access_token:
        raise AppError(
            400,
            "no_token",
            "This calendar has no OAuth tokens. Reconnect the provider to sync.",
        )
    await enqueue_calendar_sync(str(calendar.id))
    return {"queued": True, "calendarId": str(calendar.id)}


@router.post("/{calendar_id}/watch")
async def watch_calendar(
    calendar_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Register Google/Outlook push webhook for this calendar."""
    result = await db.execute(
        select(Calendar).where(Calendar.id == calendar_id, Calendar.user_id == user.id)
    )
    calendar = result.scalar_one_or_none()
    if not calendar:
        raise AppError(404, "not_found", "Calendar not found")
    out = await calendar_webhooks.ensure_calendar_webhook(db, calendar)
    if not out.get("ok") and out.get("reason") == "public_api_url_required":
        raise AppError(
            503,
            "public_url_required",
            "Set API_URL to a public HTTPS URL (not localhost) so Google/Outlook can push webhooks.",
        )
    if not out.get("ok"):
        raise AppError(502, "webhook_failed", out.get("error") or out.get("reason") or "Failed")
    return out


@router.patch("/{calendar_id}")
async def patch_calendar(
    calendar_id: UUID,
    body: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Calendar).where(Calendar.id == calendar_id, Calendar.user_id == user.id)
    )
    calendar = result.scalar_one_or_none()
    if not calendar:
        raise AppError(404, "not_found", "Calendar not found")
    if isinstance(body.get("syncEnabled"), bool):
        calendar.sync_enabled = body["syncEnabled"]
    await db.commit()
    await db.refresh(calendar)
    return {"calendar": serialize_calendar(calendar)}


@router.delete("/{calendar_id}")
async def delete_calendar(
    calendar_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Calendar).where(Calendar.id == calendar_id, Calendar.user_id == user.id)
    )
    calendar = result.scalar_one_or_none()
    if not calendar:
        raise AppError(404, "not_found", "Calendar not found")
    await db.delete(calendar)
    await db.commit()
    return {"ok": True}
