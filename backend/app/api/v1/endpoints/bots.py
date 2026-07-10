from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import BotSession, BotSessionStatus, MeetingPlatform, User
from app.services.bot_lifecycle import map_recall_status_code, normalize_status
from app.db.session import get_db
from app.services import bot_manager, recall_client
from app.services.bot_joiner import (
    find_session_by_recall_bot_id,
    persist_capture_and_finish,
)
from app.services.rag import ask

router = APIRouter(prefix="/bots", tags=["bots"])


class ScheduleBotBody(BaseModel):
    meetingUrl: str | None = None
    eventId: UUID | None = None
    platform: MeetingPlatform | None = None


class SessionAskBody(BaseModel):
    question: str
    limit: int = 5


@router.get("/status")
async def bots_status():
    return {
        "managerEnabled": settings.bots_manager_on(),
        "joinerEnabled": settings.bots_joiner_on(),
        "joinerMode": settings.bot_joiner_mode,
        "effectiveJoinerMode": settings.effective_bot_joiner_mode(),
        "zoomConfigured": bool(settings.zoom_client_id and settings.zoom_client_secret),
        "recallConfigured": settings.recall_configured(),
        "recallRegion": settings.recall_region,
    }


@router.post("/webhooks/recall")
async def recall_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_recall_secret: str | None = Header(default=None, alias="X-Recall-Secret"),
):
    """Recall status / transcript webhook. Optional shared-secret check."""
    if settings.recall_webhook_secret:
        provided = x_recall_secret or request.headers.get("authorization", "")
        if settings.recall_webhook_secret not in provided:
            raise AppError(401, "unauthorized", "Invalid Recall webhook secret")

    body: dict[str, Any] = await request.json()
    event = (body.get("event") or body.get("type") or "").lower()
    data = body.get("data") or body
    bot = data.get("bot") if isinstance(data.get("bot"), dict) else data
    bot_id = (
        bot.get("id")
        if isinstance(bot, dict)
        else data.get("bot_id") or body.get("bot_id")
    )
    if not bot_id:
        return {"ok": True, "ignored": True, "reason": "no_bot_id"}

    session = await find_session_by_recall_bot_id(db, str(bot_id))
    if not session:
        return {"ok": True, "ignored": True, "reason": "unknown_session"}

    meta = dict(session.metadata_json or {})
    meta["lastRecallEvent"] = event or "unknown"
    recall_code = recall_client.latest_status_code(bot if isinstance(bot, dict) else {})
    meta["lastRecallStatus"] = recall_code
    mapped = map_recall_status_code(str(recall_code) if recall_code else None)
    if mapped and session.status not in (
        BotSessionStatus.completed,
        BotSessionStatus.done,
        BotSessionStatus.summarizing,
        BotSessionStatus.processing,
        BotSessionStatus.failed,
        BotSessionStatus.cancelled,
    ):
        session.status = mapped
    session.metadata_json = meta
    await db.commit()

    terminal_events = {
        "bot.done",
        "bot.status_change",
        "recording.done",
        "transcript.done",
    }
    code = meta.get("lastRecallStatus")
    should_finalize = (
        event in terminal_events or recall_client.is_terminal_status(str(code) if code else None)
    ) and session.status not in {
        BotSessionStatus.completed,
        BotSessionStatus.done,
        BotSessionStatus.failed,
        BotSessionStatus.cancelled,
        BotSessionStatus.summarizing,
        BotSessionStatus.processing,
    }

    if should_finalize and settings.recall_configured():
        try:
            full_bot = await recall_client.get_bot(str(bot_id))
            if recall_client.is_terminal_status(recall_client.latest_status_code(full_bot)):
                payload = await recall_client.extract_transcript_payload(full_bot)
                result = await persist_capture_and_finish(db, session, payload)
                return {"ok": True, "finalized": True, **result}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)[:300]}

    return {"ok": True, "updated": True}


@router.get("/fleet")
async def fleet(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return {"nodes": await bot_manager.list_fleet(db)}


@router.get("/sessions")
async def sessions(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return {"sessions": await bot_manager.list_bot_sessions(db, user.id)}


@router.get("/sessions/{session_id}")
async def session_detail(
    session_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return {"session": await bot_manager.get_bot_session(db, user.id, session_id)}


@router.post("/sessions", status_code=201)
async def schedule_session(
    body: ScheduleBotBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await bot_manager.schedule_bot(
        db,
        user.id,
        meeting_url=body.meetingUrl,
        event_id=body.eventId,
        platform=body.platform,
    )
    return {"session": session}


@router.post("/sessions/{session_id}/cancel")
async def cancel_session(
    session_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await bot_manager.cancel_bot_session(db, user.id, session_id)
    return {"session": session}


@router.post("/sessions/{session_id}/ask")
async def ask_session(
    session_id: UUID,
    body: SessionAskBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Ask questions against a bot session transcript + indexed notes (in-meeting assistant lite)."""
    result = await db.execute(
        select(BotSession)
        .options(
            selectinload(BotSession.transcript),
        )
        .where(BotSession.id == session_id, BotSession.user_id == user.id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise AppError(404, "not_found", "Bot session not found")

    live = ""
    if session.transcript and session.transcript.full_text:
        live = session.transcript.full_text
    answer = await ask(
        db,
        user.id,
        body.question,
        body.limit,
        meeting_note_id=session.meeting_note_id,
        extra_context=live or None,
    )
    answer["sessionId"] = str(session.id)
    answer["sessionStatus"] = normalize_status(
        session.status.value if hasattr(session.status, "value") else session.status
    )
    return answer
