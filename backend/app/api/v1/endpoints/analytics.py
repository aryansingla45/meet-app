from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import AuditLog, Calendar, Event, MeetingRequest, User
from app.db.session import get_db
from app.services.serializers import serialize_meeting_request

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _week_bounds(anchor: datetime) -> tuple[datetime, datetime]:
    # Monday-start week
    weekday = anchor.weekday()  # Mon=0
    start = (anchor - timedelta(days=weekday)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end = start + timedelta(days=7) - timedelta(microseconds=1)
    return start, end


def _summarize(events: list[Event]) -> dict:
    meeting_minutes = 0
    focus_minutes = 0
    by_day: dict[str, float] = {}
    by_type = {"meetings": 0, "focus": 0, "aiCreated": 0}
    for e in events:
        mins = max(0, (e.end_time - e.start_time).total_seconds() / 60)
        day = e.start_time.strftime("%a")
        by_day[day] = by_day.get(day, 0) + mins / 60
        if e.is_focus_block:
            focus_minutes += mins
            by_type["focus"] += 1
        else:
            meeting_minutes += mins
            by_type["meetings"] += 1
        if e.created_by_ai:
            by_type["aiCreated"] += 1
    return {
        "meetingHours": round(meeting_minutes / 60, 1),
        "focusHours": round(focus_minutes / 60, 1),
        "eventCount": len(events),
        "byDay": by_day,
        "byType": by_type,
    }


@router.get("/weekly")
async def weekly(
    week: datetime | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    anchor = week or datetime.utcnow()
    from_, to = _week_bounds(anchor)
    prev_from, prev_to = from_ - timedelta(days=7), to - timedelta(days=7)

    async def load(start: datetime, end: datetime) -> list[Event]:
        result = await db.execute(
            select(Event)
            .join(Calendar, Event.calendar_id == Calendar.id)
            .where(
                Calendar.user_id == user.id,
                Event.start_time >= start,
                Event.start_time <= end,
            )
        )
        return list(result.scalars().all())

    current_events = await load(from_, to)
    prev_events = await load(prev_from, prev_to)
    current = _summarize(current_events)
    previous = _summarize(prev_events)
    focus_goal = 16
    if current["meetingHours"] > previous["meetingHours"] + 2:
        recommendation = (
            "Meeting load is up vs last week. Consider consolidating recurring reviews."
        )
    elif current["focusHours"] < focus_goal * 0.6:
        recommendation = (
            "Focus time is below your 16h weekly goal. Block mornings for deep work."
        )
    else:
        recommendation = "Nice balance this week. Keep protecting focus blocks."

    return {
        "weekStart": from_.isoformat(),
        "weekEnd": to.isoformat(),
        "current": current,
        "previous": previous,
        "focusGoalHours": focus_goal,
        "recommendation": recommendation,
    }


@router.get("/meeting-requests")
async def meeting_requests(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MeetingRequest)
        .where(MeetingRequest.user_id == user.id)
        .order_by(MeetingRequest.created_at.desc())
        .limit(50)
    )
    items = result.scalars().all()
    return {"meetingRequests": [serialize_meeting_request(m) for m in items]}


@router.get("/audit")
async def audit(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(AuditLog)
        .where(AuditLog.user_id == user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
    )
    logs = result.scalars().all()
    return {
        "audit": [
            {
                "id": str(a.id),
                "action": a.action,
                "resourceType": a.resource_type,
                "resourceId": a.resource_id,
                "createdAt": a.created_at.isoformat() if a.created_at else None,
            }
            for a in logs
        ]
    }


@router.get("/digest")
async def weekly_digest_preview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Preview the weekly email digest body (also used by the digest worker)."""
    data = await weekly(week=None, user=user, db=db)
    cur = data["current"]
    text = (
        f"Weekly digest for {user.name or user.email}\n\n"
        f"Meeting hours: {cur['meetingHours']}\n"
        f"Focus hours: {cur['focusHours']}\n"
        f"Events: {cur['eventCount']}\n\n"
        f"{data['recommendation']}\n"
    )
    return {"subject": "Your Meet weekly digest", "text": text, "stats": data}


@router.post("/digest/send")
async def send_weekly_digest(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    prefs = (user.preferences_json or {}).get("notifications") or {}
    if prefs.get("email") is False:
        raise AppError(400, "email_disabled", "Enable email notifications in preferences")
    preview = await weekly_digest_preview(user=user, db=db)
    from app.services.email_service import send_email

    result = await send_email(
        db,
        user=user,
        to=[user.email],
        subject=preview["subject"],
        text_body=preview["text"],
    )
    return {"email": result, "preview": preview}
