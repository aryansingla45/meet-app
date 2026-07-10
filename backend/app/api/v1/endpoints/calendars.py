from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import Calendar, User
from app.db.session import get_db
from app.services.google_oauth import get_google_auth_url
from app.services.microsoft_oauth import get_microsoft_auth_url
from app.services.serializers import serialize_calendar
from app.workers.sync import enqueue_calendar_sync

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


@router.post("/connect/google")
async def connect_google(user: User = Depends(get_current_user)):
    if not settings.google_configured():
        raise AppError(503, "google_not_configured", "Google OAuth is not configured")
    return {"url": get_google_auth_url(f"connect:{user.id}")}


@router.post("/connect/outlook")
async def connect_outlook(user: User = Depends(get_current_user)):
    if not settings.microsoft_configured():
        raise AppError(
            503, "microsoft_not_configured", "Microsoft OAuth is not configured"
        )
    return {"url": get_microsoft_auth_url(f"connect:{user.id}")}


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
