import time
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import ConfirmBody, ParseRequestBody, ProposeTimesBody
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import MeetingRequest, MeetingRequestStatus, User
from app.db.session import get_db
from app.services.conflicts import find_conflicts_for_user
from app.services.events import create_event
from app.services.freebusy import freebusy_for_emails
from app.services.nlu import parse_scheduling_request
from app.services.propose import propose_times
from app.services.serializers import serialize_event, serialize_meeting_request

router = APIRouter(prefix="/scheduling", tags=["scheduling"])


class FreeBusyBody(BaseModel):
    emails: list[str] = []
    start: datetime
    end: datetime


@router.post("/parse-request")
async def parse_request(
    body: ParseRequestBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    started = time.perf_counter()
    intent = await parse_scheduling_request(body.text, user.timezone)
    mr = MeetingRequest(
        user_id=user.id,
        request_text=body.text,
        request_type=intent.get("intent"),
        parsed_intent=intent,
        status=MeetingRequestStatus.parsed,
        processing_time_ms=int((time.perf_counter() - started) * 1000),
    )
    db.add(mr)
    await db.commit()
    await db.refresh(mr)

    conflicts = []
    proposals = []
    if intent.get("startTime") and intent.get("endTime"):
        start = datetime.fromisoformat(intent["startTime"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(intent["endTime"].replace("Z", "+00:00"))
        conflicts = await find_conflicts_for_user(db, user.id, start, end)
        if conflicts:
            proposals = await propose_times(
                db,
                user.id,
                duration_minutes=intent.get("durationMinutes") or 30,
            )
    elif intent.get("intent") in ("schedule", "focus_block"):
        proposals = await propose_times(
            db,
            user.id,
            duration_minutes=intent.get("durationMinutes") or 30,
        )

    return {
        "meetingRequestId": str(mr.id),
        "intent": intent,
        "conflicts": [serialize_event(c) for c in conflicts],
        "proposals": proposals,
    }


@router.post("/propose-times")
async def propose(
    body: ProposeTimesBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    slots = await propose_times(
        db,
        user.id,
        duration_minutes=body.durationMinutes,
        earliest=body.from_,
        latest=body.to,
    )
    return {"proposals": slots}


@router.get("/availability")
async def availability(
    from_: datetime = Query(alias="from"),
    to: datetime = Query(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.services.events import list_events

    events = await list_events(db, user.id, start=from_, end=to)
    return {
        "from": from_.isoformat(),
        "to": to.isoformat(),
        "busy": events,
    }


@router.post("/freebusy")
async def freebusy(
    body: FreeBusyBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Multi-attendee free/busy for Meet users (+ empty stubs for external emails)."""
    return await freebusy_for_emails(
        db,
        organizer_id=user.id,
        emails=body.emails,
        start=body.start,
        end=body.end,
    )


@router.post("/confirm")
async def confirm(
    body: ConfirmBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MeetingRequest).where(
            MeetingRequest.id == body.meetingRequestId,
            MeetingRequest.user_id == user.id,
        )
    )
    mr = result.scalar_one_or_none()
    if not mr:
        raise AppError(404, "not_found", "Meeting request not found")

    title = body.title or (mr.parsed_intent or {}).get("title") or "Meeting"
    created = await create_event(
        db,
        user.id,
        {
            "title": title,
            "startTime": body.startTime,
            "endTime": body.endTime,
            "attendees": [{"email": a} if "@" in a else {"name": a} for a in body.attendees],
            "isFocusBlock": body.isFocusBlock
            or (mr.parsed_intent or {}).get("intent") == "focus_block",
            "createdByAi": True,
        },
        create_audit_log=True,
    )
    # create_event may raise on conflict — soften: if AppError 409, still try without check
    event_id = created.get("event", {}).get("id") if isinstance(created, dict) else None
    if event_id:
        mr.created_event_id = UUID(event_id)
    mr.status = MeetingRequestStatus.confirmed
    await db.commit()
    return {
        "meetingRequest": serialize_meeting_request(mr),
        **created,
    }
