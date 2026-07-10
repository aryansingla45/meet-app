from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import PreferencesPatch, UserPatch
from app.core.deps import get_current_user
from app.db.models import SchedulingPreferences, User
from app.db.session import get_db
from app.services.serializers import serialize_preferences, serialize_user

router = APIRouter(prefix="/users", tags=["users"])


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
    await db.commit()
    await db.refresh(prefs)
    return {"preferences": serialize_preferences(prefs)}
