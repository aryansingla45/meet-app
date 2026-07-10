from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import PreferencesPatch, UserPatch
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import (
    Calendar,
    Event,
    MeetingNote,
    MeetingRequest,
    SchedulingPreferences,
    User,
)
from app.db.session import get_db
from app.services import mfa as mfa_svc
from app.services.serializers import serialize_preferences, serialize_user

router = APIRouter(prefix="/users", tags=["users"])


class NotificationPrefsBody(BaseModel):
    inApp: bool | None = None
    email: bool | None = None
    botDone: bool | None = None
    weeklyDigest: bool | None = None


class MfaEnableBody(BaseModel):
    code: str


@router.patch("/me")
async def patch_me(
    body: UserPatch,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if body.name is not None:
        user.name = body.name
    if body.timezone is not None:
        user.timezone = body.timezone
    if body.workHoursStart is not None:
        user.work_hours_start = body.workHoursStart
    if body.workHoursEnd is not None:
        user.work_hours_end = body.workHoursEnd
    if body.preferences is not None:
        merged = dict(user.preferences_json or {})
        merged.update(body.preferences)
        user.preferences_json = merged
    await db.commit()
    await db.refresh(user)
    return {"user": serialize_user(user)}


@router.patch("/me/preferences")
async def patch_preferences(
    body: PreferencesPatch,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(SchedulingPreferences).where(SchedulingPreferences.user_id == user.id)
    )
    prefs = result.scalar_one_or_none()
    if not prefs:
        prefs = SchedulingPreferences(user_id=user.id)
        db.add(prefs)
    if body.minMeetingGapMinutes is not None:
        prefs.min_meeting_gap_minutes = body.minMeetingGapMinutes
    if body.maxMeetingsPerDay is not None:
        prefs.max_meetings_per_day = body.maxMeetingsPerDay
    if body.preferredMeetingDuration is not None:
        prefs.preferred_meeting_duration = body.preferredMeetingDuration
    if body.noMeetingAfterTime is not None:
        prefs.no_meeting_after_time = body.noMeetingAfterTime
    if body.focusBlocksEnabled is not None:
        prefs.focus_blocks_enabled = body.focusBlocksEnabled
    if body.travelBufferMinutes is not None:
        prefs.travel_buffer_minutes = body.travelBufferMinutes
    if body.doNotDisturbHours is not None:
        prefs.do_not_disturb_hours = body.doNotDisturbHours
    if body.lunchTimeStart is not None:
        prefs.lunch_time_start = body.lunchTimeStart
    if body.lunchTimeEnd is not None:
        prefs.lunch_time_end = body.lunchTimeEnd
    if body.preferredMeetingDays is not None:
        prefs.preferred_meeting_days = body.preferredMeetingDays
    await db.commit()
    await db.refresh(prefs)
    return {"preferences": serialize_preferences(prefs)}


@router.get("/me/notification-preferences")
async def get_notification_prefs(user: User = Depends(get_current_user)):
    prefs = (user.preferences_json or {}).get("notifications") or {}
    return {
        "notifications": {
            "inApp": prefs.get("inApp", True),
            "email": prefs.get("email", True),
            "botDone": prefs.get("botDone", True),
            "weeklyDigest": prefs.get("weeklyDigest", False),
        }
    }


@router.put("/me/notification-preferences")
async def put_notification_prefs(
    body: NotificationPrefsBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    root = dict(user.preferences_json or {})
    notif = dict(root.get("notifications") or {})
    for key, attr in (
        ("inApp", body.inApp),
        ("email", body.email),
        ("botDone", body.botDone),
        ("weeklyDigest", body.weeklyDigest),
    ):
        if attr is not None:
            notif[key] = attr
    root["notifications"] = notif
    user.preferences_json = root
    await db.commit()
    return {"notifications": notif}


@router.post("/me/mfa/setup")
async def mfa_setup(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    secret = mfa_svc.generate_totp_secret()
    user.preferences_json = mfa_svc.store_mfa_secret(user.preferences_json, secret)
    await db.commit()
    return {
        "secret": secret,
        "otpauthUrl": mfa_svc.provisioning_uri(secret, user.email),
        "enabled": False,
    }


@router.post("/me/mfa/enable")
async def mfa_enable(
    body: MfaEnableBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    secret = mfa_svc.mfa_secret_from_prefs(user.preferences_json)
    if not secret:
        raise AppError(400, "mfa_not_setup", "Call /users/me/mfa/setup first")
    if not mfa_svc.verify_totp(secret, body.code):
        raise AppError(400, "invalid_code", "Invalid authenticator code")
    user.preferences_json = mfa_svc.enable_mfa(user.preferences_json)
    await db.commit()
    return {"enabled": True}


@router.get("/me/mfa/status")
async def mfa_status(user: User = Depends(get_current_user)):
    return {"enabled": mfa_svc.mfa_enabled(user.preferences_json)}


@router.get("/me/export")
async def export_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """GDPR-style data export for the current user."""
    calendars = (
        await db.execute(select(Calendar).where(Calendar.user_id == user.id))
    ).scalars().all()
    events = (
        await db.execute(
            select(Event)
            .join(Calendar, Event.calendar_id == Calendar.id)
            .where(Calendar.user_id == user.id)
            .limit(5000)
        )
    ).scalars().all()
    notes = (
        await db.execute(select(MeetingNote).where(MeetingNote.user_id == user.id))
    ).scalars().all()
    requests = (
        await db.execute(
            select(MeetingRequest)
            .where(MeetingRequest.user_id == user.id)
            .order_by(MeetingRequest.created_at.desc())
            .limit(500)
        )
    ).scalars().all()
    return {
        "exportedAt": __import__("datetime").datetime.utcnow().isoformat() + "Z",
        "user": serialize_user(user),
        "calendars": [
            {
                "id": str(c.id),
                "provider": c.provider.value if hasattr(c.provider, "value") else c.provider,
                "name": c.name,
                "externalCalendarId": c.external_calendar_id,
            }
            for c in calendars
        ],
        "events": [
            {
                "id": str(e.id),
                "title": e.title,
                "startTime": e.start_time.isoformat() if e.start_time else None,
                "endTime": e.end_time.isoformat() if e.end_time else None,
                "rrule": e.rrule,
            }
            for e in events
        ],
        "notes": [
            {"id": str(n.id), "title": n.title, "content": n.content, "source": n.source}
            for n in notes
        ],
        "meetingRequests": [
            {
                "id": str(r.id),
                "requestText": r.request_text,
                "status": r.status.value if hasattr(r.status, "value") else r.status,
            }
            for r in requests
        ],
    }


@router.delete("/me")
async def delete_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """GDPR delete — removes the user and cascaded data."""
    uid = user.id
    await db.delete(user)
    await db.commit()
    return {"ok": True, "deletedUserId": str(uid)}
