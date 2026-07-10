from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import AppError
from app.db.models import (
    BotFleetNode,
    BotSession,
    BotSessionStatus,
    BotTranscript,
    Calendar,
    Event,
    MeetingPlatform,
)
from app.services.notifications import create_notification
from app.workers.queue import enqueue_bot_join


_URL_RE = re.compile(r"https?://[^\s<>\"]+", re.I)


def detect_platform(meeting_url: str) -> MeetingPlatform:
    url = meeting_url.lower()
    if "zoom.us" in url or "zoom.com" in url:
        return MeetingPlatform.zoom
    if "meet.google.com" in url:
        return MeetingPlatform.google_meet
    if "teams.microsoft.com" in url or "teams.live.com" in url:
        return MeetingPlatform.teams
    if settings.effective_bot_joiner_mode() == "simulated":
        return MeetingPlatform.simulated
    return MeetingPlatform.unknown


def extract_meeting_url(*texts: str | None) -> str | None:
    for text in texts:
        if not text:
            continue
        match = _URL_RE.search(text)
        if match:
            return match.group(0).rstrip(").,;")
    return None


from app.services.bot_lifecycle import normalize_status


def serialize_bot_session(session: BotSession) -> dict[str, Any]:
    raw_status = session.status.value if hasattr(session.status, "value") else session.status
    status = normalize_status(raw_status)
    meta = session.metadata_json or {}
    return {
        "id": str(session.id),
        "userId": str(session.user_id),
        "eventId": str(session.event_id) if session.event_id else None,
        "fleetNodeId": str(session.fleet_node_id) if session.fleet_node_id else None,
        "platform": session.platform.value if hasattr(session.platform, "value") else session.platform,
        "meetingUrl": session.meeting_url,
        "status": status,
        "legacyStatus": raw_status,
        "lifecycle": meta.get("lifecycle") or status,
        "botControls": meta.get("botControls"),
        "lastRecallStatus": meta.get("lastRecallStatus"),
        "errorMessage": session.error_message,
        "joinedAt": session.joined_at.isoformat() if session.joined_at else None,
        "leftAt": session.left_at.isoformat() if session.left_at else None,
        "meetingNoteId": str(session.meeting_note_id) if session.meeting_note_id else None,
        "metadata": meta,
        "createdAt": session.created_at.isoformat() if session.created_at else None,
        "updatedAt": session.updated_at.isoformat() if session.updated_at else None,
        "recording": (
            {
                "id": str(session.recording.id),
                "storageUri": session.recording.storage_uri,
                "mimeType": session.recording.mime_type,
                "durationSeconds": session.recording.duration_seconds,
            }
            if session.recording
            else None
        ),
        "transcript": (
            {
                "id": str(session.transcript.id),
                "fullText": session.transcript.full_text,
                "language": session.transcript.language,
                "segments": [
                    {
                        "speaker": s.speaker,
                        "text": s.text,
                        "startMs": s.start_ms,
                        "endMs": s.end_ms,
                    }
                    for s in (session.transcript.segments or [])
                ],
            }
            if session.transcript
            else None
        ),
    }


async def ensure_default_fleet(db: AsyncSession) -> BotFleetNode:
    result = await db.execute(
        select(BotFleetNode).where(BotFleetNode.name == "local-sim-1")
    )
    node = result.scalar_one_or_none()
    if node:
        return node
    node = BotFleetNode(
        name="local-sim-1",
        platform=MeetingPlatform.simulated,
        capacity=5,
        is_online=True,
        metadata_json={"mode": settings.bot_joiner_mode},
    )
    db.add(node)
    await db.commit()
    await db.refresh(node)
    return node


async def _pick_fleet_node(db: AsyncSession, platform: MeetingPlatform) -> BotFleetNode:
    await ensure_default_fleet(db)
    result = await db.execute(
        select(BotFleetNode)
        .where(BotFleetNode.is_online.is_(True))
        .order_by(BotFleetNode.active_sessions.asc())
    )
    nodes = list(result.scalars().all())
    for node in nodes:
        if node.active_sessions < node.capacity:
            # Prefer matching platform, else simulated node
            if node.platform == platform or node.platform == MeetingPlatform.simulated:
                return node
    if nodes:
        return nodes[0]
    raise AppError(503, "no_fleet", "No bot fleet nodes available")


async def schedule_bot(
    db: AsyncSession,
    user_id: UUID,
    *,
    meeting_url: str | None = None,
    event_id: UUID | None = None,
    platform: MeetingPlatform | None = None,
) -> dict[str, Any]:
    if not settings.bots_manager_on():
        raise AppError(503, "bots_disabled", "Bot manager is disabled")

    event: Event | None = None
    if event_id:
        result = await db.execute(
            select(Event)
            .join(Calendar, Event.calendar_id == Calendar.id)
            .where(Event.id == event_id, Calendar.user_id == user_id)
        )
        event = result.scalar_one_or_none()
        if not event:
            raise AppError(404, "not_found", "Event not found")

    url = meeting_url or (
        extract_meeting_url(event.location if event else None, event.description if event else None)
    )
    if not url:
        raise AppError(
            400,
            "meeting_url_required",
            "Provide meetingUrl or an event with a Meet/Zoom/Teams link",
        )

    resolved_platform = platform or detect_platform(url)
    mode = settings.effective_bot_joiner_mode()
    if mode == "simulated" and resolved_platform != MeetingPlatform.simulated:
        # Still join via simulator but record intended platform
        pass

    node = await _pick_fleet_node(db, resolved_platform)
    session = BotSession(
        user_id=user_id,
        event_id=event.id if event else None,
        fleet_node_id=node.id,
        platform=resolved_platform
        if mode != "simulated"
        else MeetingPlatform.simulated,
        meeting_url=url,
        status=BotSessionStatus.queued,
        metadata_json={
            "requestedPlatform": resolved_platform.value,
            "eventTitle": event.title if event else None,
            "joinerMode": mode,
        },
    )
    db.add(session)
    node.active_sessions = (node.active_sessions or 0) + 1
    await db.commit()
    await db.refresh(session)

    await enqueue_bot_join(str(session.id))
    # Also kick inline so local API (without a separate worker) can drive joiners.
    from app.services.bot_joiner import run_bot_session

    asyncio.create_task(run_bot_session({}, str(session.id)))

    await create_notification(
        db,
        user_id,
        type="bot.queued",
        title="Meeting bot queued",
        body=f"Bot will join: {url}",
        payload={"sessionId": str(session.id)},
    )

    result = await db.execute(
        select(BotSession)
        .options(
            selectinload(BotSession.recording),
            selectinload(BotSession.transcript).selectinload(BotTranscript.segments),
        )
        .where(BotSession.id == session.id)
    )
    loaded = result.scalar_one()
    return serialize_bot_session(loaded)


async def list_bot_sessions(
    db: AsyncSession,
    user_id: UUID,
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    result = await db.execute(
        select(BotSession)
        .options(
            selectinload(BotSession.recording),
            selectinload(BotSession.transcript).selectinload(BotTranscript.segments),
        )
        .where(BotSession.user_id == user_id)
        .order_by(BotSession.created_at.desc())
        .limit(limit)
    )
    return [serialize_bot_session(s) for s in result.scalars().all()]


async def get_bot_session(
    db: AsyncSession,
    user_id: UUID,
    session_id: UUID,
) -> dict[str, Any]:
    result = await db.execute(
        select(BotSession)
        .options(
            selectinload(BotSession.recording),
            selectinload(BotSession.transcript).selectinload(BotTranscript.segments),
        )
        .where(BotSession.id == session_id, BotSession.user_id == user_id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise AppError(404, "not_found", "Bot session not found")
    return serialize_bot_session(session)


async def cancel_bot_session(
    db: AsyncSession,
    user_id: UUID,
    session_id: UUID,
) -> dict[str, Any]:
    result = await db.execute(
        select(BotSession).where(BotSession.id == session_id, BotSession.user_id == user_id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise AppError(404, "not_found", "Bot session not found")
    if session.status in (
        BotSessionStatus.completed,
        BotSessionStatus.done,
        BotSessionStatus.failed,
        BotSessionStatus.cancelled,
    ):
        return serialize_bot_session(session)

    recall_id = (session.metadata_json or {}).get("recallBotId")
    if recall_id and settings.recall_configured():
        try:
            from app.services import recall_client

            await recall_client.leave_bot(str(recall_id))
        except Exception:  # noqa: BLE001
            pass

    session.status = BotSessionStatus.cancelled
    session.left_at = datetime.now(timezone.utc)
    session.error_message = "Cancelled by user"
    if session.fleet_node_id:
        node = (
            await db.execute(
                select(BotFleetNode).where(BotFleetNode.id == session.fleet_node_id)
            )
        ).scalar_one_or_none()
        if node and node.active_sessions > 0:
            node.active_sessions -= 1
    await db.commit()
    return await get_bot_session(db, user_id, session_id)


async def list_fleet(db: AsyncSession) -> list[dict[str, Any]]:
    await ensure_default_fleet(db)
    result = await db.execute(select(BotFleetNode).order_by(BotFleetNode.name.asc()))
    return [
        {
            "id": str(n.id),
            "name": n.name,
            "platform": n.platform.value if hasattr(n.platform, "value") else n.platform,
            "capacity": n.capacity,
            "activeSessions": n.active_sessions,
            "isOnline": n.is_online,
            "metadata": n.metadata_json or {},
        }
        for n in result.scalars().all()
    ]
