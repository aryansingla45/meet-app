"""Meeting bot joiner adapters + post-meeting pipeline."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.db.models import (
    BotFleetNode,
    BotRecording,
    BotSession,
    BotSessionStatus,
    BotTranscript,
    BotTranscriptSegment,
    MeetingNote,
    MeetingPlatform,
)
from app.db.session import SessionLocal
from app.services import recall_client
from app.services.bot_lifecycle import map_recall_status_code, normalize_status
from app.services.meeting_summary import build_structured_summary, format_summary_markdown
from app.services.notifications import create_notification


class JoinerAdapter(Protocol):
    async def join_and_capture(
        self, session: BotSession, *, on_status: Any | None = None
    ) -> dict[str, Any]:
        """Return recording + transcript payload."""


async def _persist_recall_bot_id(session: BotSession, bot_id: str, meta: dict[str, Any]) -> None:
    meta["recallBotId"] = bot_id
    meta["joiner"] = "recall"
    session.metadata_json = meta
    async with SessionLocal() as db:
        row = (
            await db.execute(select(BotSession).where(BotSession.id == session.id))
        ).scalar_one_or_none()
        if row:
            row.metadata_json = {**(row.metadata_json or {}), **meta}
            await db.commit()


class SimulatedJoiner:
    """Local joiner that walks the full lifecycle for demos."""

    async def join_and_capture(
        self, session: BotSession, *, on_status: Any | None = None
    ) -> dict[str, Any]:
        async def set_status(status: BotSessionStatus, **fields: Any) -> None:
            if on_status:
                await on_status(status, **fields)
            await asyncio.sleep(0.4)

        await set_status(BotSessionStatus.joining)
        await set_status(BotSessionStatus.waiting_admission)
        await set_status(BotSessionStatus.connected, joined_at=datetime.now(timezone.utc))
        await set_status(BotSessionStatus.recording)
        await set_status(BotSessionStatus.transcribing)

        title = (session.metadata_json or {}).get("eventTitle") or "Meeting"
        segments = [
            {
                "speaker": "Alex",
                "text": f"Thanks everyone for joining {title}. What's the pricing for enterprise?",
                "start_ms": 0,
                "end_ms": 4000,
            },
            {
                "speaker": "Sam",
                "text": "We should ship the bot manager this week and keep Zoom join for later.",
                "start_ms": 4000,
                "end_ms": 9000,
            },
            {
                "speaker": "Alex",
                "text": "Agreed. Action item: Sam owns the joiner adapter interface by Friday.",
                "start_ms": 9000,
                "end_ms": 14000,
            },
        ]
        full_text = "\n".join(f"{s['speaker']}: {s['text']}" for s in segments)
        meta = dict(session.metadata_json or {})
        meta["botControls"] = {
            "cameraDisabled": True,
            "micMuted": True,
            "waitedForAdmission": True,
            "leftAfterMeetingEnd": True,
        }
        session.metadata_json = meta
        return {
            "storage_uri": f"sim://recordings/{session.id}.wav",
            "mime_type": "audio/wav",
            "duration_seconds": 14,
            "bytes_size": 0,
            "language": "en",
            "full_text": full_text,
            "segments": segments,
        }


class RecallJoiner:
    """Live join via Recall.ai with admission wait, reconnect, auto-leave."""

    POLL_SECONDS = 10
    MAX_WAIT_SECONDS = 60 * 60 * 3

    async def join_and_capture(
        self, session: BotSession, *, on_status: Any | None = None
    ) -> dict[str, Any]:
        if not settings.recall_configured():
            raise RuntimeError(
                "RECALL_API_KEY not set. Add it to .env or use BOT_JOINER_MODE=simulated"
            )
        if not session.meeting_url:
            raise RuntimeError("meeting_url required for live join")

        meta = dict(session.metadata_json or {})
        meta["botControls"] = {
            "cameraDisabled": True,
            "micMuted": True,
            "waitedForAdmission": True,
            "reconnectEnabled": True,
            "leftAfterMeetingEnd": True,
        }
        session.metadata_json = meta

        bot_id = meta.get("recallBotId")
        if not bot_id:
            if on_status:
                await on_status(BotSessionStatus.joining)
            created = await recall_client.create_bot(
                meeting_url=session.meeting_url,
                bot_name="Meet Assistant",
                metadata={"sessionId": str(session.id), "userId": str(session.user_id)},
            )
            bot_id = created.get("id")
            if not bot_id:
                raise RuntimeError(f"Recall did not return a bot id: {created}")
            await _persist_recall_bot_id(session, str(bot_id), meta)
            bot_id = str(bot_id)

        reconnect_attempts = int(meta.get("reconnectAttempts") or 0)
        elapsed = 0
        bot: dict[str, Any] = {}
        admitted = False
        in_call = False

        while elapsed <= self.MAX_WAIT_SECONDS:
            bot = await recall_client.get_bot(str(bot_id))
            code = recall_client.latest_status_code(bot)
            mapped = map_recall_status_code(code)

            if mapped and on_status:
                await on_status(mapped, recallStatus=code)

            if recall_client.is_waiting_room(code):
                if on_status:
                    await on_status(BotSessionStatus.waiting_admission, recallStatus=code)
            elif recall_client.is_in_call(code):
                admitted = True
                in_call = True
                if "recording" in (code or "").lower():
                    if on_status:
                        await on_status(BotSessionStatus.recording, recallStatus=code)
                else:
                    if on_status:
                        await on_status(
                            BotSessionStatus.connected,
                            joined_at=datetime.now(timezone.utc),
                            recallStatus=code,
                        )
                if on_status:
                    await on_status(BotSessionStatus.transcribing, recallStatus=code)

            if recall_client.is_failed_status(code):
                raise RuntimeError(f"Recall bot failed with status={code}")

            if recall_client.is_recoverable_disconnect(code) and reconnect_attempts < settings.bot_reconnect_max_attempts:
                reconnect_attempts += 1
                meta["reconnectAttempts"] = reconnect_attempts
                session.metadata_json = meta
                await asyncio.sleep(settings.bot_reconnect_delay_sec)
                try:
                    await recall_client.leave_bot(str(bot_id))
                except Exception:  # noqa: BLE001
                    pass
                created = await recall_client.create_bot(
                    meeting_url=session.meeting_url,
                    bot_name="Meet Assistant",
                    metadata={
                        "sessionId": str(session.id),
                        "userId": str(session.user_id),
                        "reconnectOf": str(bot_id),
                    },
                )
                new_id = created.get("id")
                if new_id:
                    bot_id = str(new_id)
                    await _persist_recall_bot_id(session, bot_id, meta)
                    if on_status:
                        await on_status(BotSessionStatus.joining, recallStatus="reconnecting")
                    elapsed = 0
                    continue

            if recall_client.is_terminal_status(code):
                if in_call or admitted:
                    try:
                        await recall_client.leave_bot(str(bot_id))
                    except Exception:  # noqa: BLE001
                        pass
                await asyncio.sleep(5)
                bot = await recall_client.get_bot(str(bot_id))
                return await recall_client.extract_transcript_payload(bot)

            await asyncio.sleep(self.POLL_SECONDS)
            elapsed += self.POLL_SECONDS

        raise RuntimeError(
            f"Recall bot {bot_id} timed out after {self.MAX_WAIT_SECONDS}s "
            f"(last={recall_client.latest_status_code(bot)})"
        )


class ZoomJoiner:
    async def join_and_capture(
        self, session: BotSession, *, on_status: Any | None = None
    ) -> dict[str, Any]:
        if settings.recall_configured():
            return await RecallJoiner().join_and_capture(session, on_status=on_status)
        raise RuntimeError(
            "Native Zoom Meeting SDK join is not implemented. "
            "Set RECALL_API_KEY for live Zoom/Meet/Teams join, or BOT_JOINER_MODE=simulated."
        )


class MeetJoiner:
    async def join_and_capture(
        self, session: BotSession, *, on_status: Any | None = None
    ) -> dict[str, Any]:
        if settings.recall_configured():
            return await RecallJoiner().join_and_capture(session, on_status=on_status)
        raise RuntimeError(
            "Google Meet live join needs RECALL_API_KEY, or use BOT_JOINER_MODE=simulated."
        )


def get_joiner(platform: MeetingPlatform) -> JoinerAdapter:
    mode = settings.effective_bot_joiner_mode()
    if mode == "simulated" or platform == MeetingPlatform.simulated:
        return SimulatedJoiner()
    if mode == "recall":
        return RecallJoiner()
    if platform == MeetingPlatform.zoom or mode == "zoom":
        return ZoomJoiner()
    if platform == MeetingPlatform.google_meet or mode == "meet":
        return MeetJoiner()
    if platform == MeetingPlatform.teams and settings.recall_configured():
        return RecallJoiner()
    if settings.recall_configured():
        return RecallJoiner()
    return SimulatedJoiner()


async def _set_status(
    db: AsyncSession,
    session: BotSession,
    status: BotSessionStatus,
    **fields: Any,
) -> None:
    session.status = status
    meta = dict(session.metadata_json or {})
    meta["lifecycle"] = normalize_status(status)
    meta["lastStatusAt"] = datetime.now(timezone.utc).isoformat()
    session.metadata_json = meta
    for key, value in fields.items():
        if key == "recallStatus":
            meta["lastRecallStatus"] = value
            session.metadata_json = meta
        else:
            setattr(session, key, value)
    await db.commit()
    await db.refresh(session)


async def _release_fleet(db: AsyncSession, session: BotSession) -> None:
    if not session.fleet_node_id:
        return
    node = (
        await db.execute(select(BotFleetNode).where(BotFleetNode.id == session.fleet_node_id))
    ).scalar_one_or_none()
    if node and node.active_sessions > 0:
        node.active_sessions -= 1
        await db.commit()


async def _create_notes_from_transcript(
    db: AsyncSession,
    session: BotSession,
    full_text: str,
    segments: list[dict[str, Any]] | None = None,
    *,
    structured: dict[str, Any] | None = None,
) -> MeetingNote:
    title = (session.metadata_json or {}).get("eventTitle") or "Meeting transcript"
    if not structured:
        structured = await build_structured_summary(title=title, transcript=full_text)
    content = format_summary_markdown(title, structured)
    note = MeetingNote(
        user_id=session.user_id,
        event_id=session.event_id,
        title=f"Bot notes: {title}",
        content=content,
        transcript=full_text,
        source="meeting_bot",
    )
    db.add(note)
    await db.flush()

    from app.services.rag import chunk_text, index_chunks

    pieces: list[dict[str, Any]] = []
    for chunk in chunk_text(f"{note.title}\n\n{note.content}"):
        pieces.append(
            {
                "content": chunk,
                "metadata": {
                    "title": note.title,
                    "source": "meeting_bot",
                    "sessionId": str(session.id),
                },
            }
        )
    for seg in segments or []:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        pieces.append(
            {
                "content": f"{seg.get('speaker') or 'Speaker'}: {text}",
                "metadata": {
                    "title": note.title,
                    "source": "meeting_bot",
                    "sessionId": str(session.id),
                    "speaker": seg.get("speaker") or "Speaker",
                    "startMs": int(seg.get("start_ms") or 0),
                    "endMs": int(seg.get("end_ms") or 0),
                    "kind": "speaker_segment",
                },
            }
        )

    await index_chunks(
        db, user_id=session.user_id, meeting_note_id=note.id, pieces=pieces
    )
    session.meeting_note_id = note.id
    meta = dict(session.metadata_json or {})
    meta["structuredSummary"] = structured
    session.metadata_json = meta
    await db.commit()
    await db.refresh(note)
    return note


async def persist_capture_and_finish(
    db: AsyncSession,
    session: BotSession,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Shared post-meeting path used by the worker and Recall webhooks."""
    await _set_status(db, session, BotSessionStatus.summarizing)

    storage_uri = payload.get("storage_uri")
    mime_type = payload.get("mime_type") or "audio/wav"
    bytes_size = payload.get("bytes_size")
    try:
        from app.services.bot_storage import maybe_upload_recording

        uploaded = await maybe_upload_recording(
            session_id=str(session.id),
            storage_uri=storage_uri,
            mime_type=mime_type,
        )
        if uploaded.get("storage_uri"):
            storage_uri = uploaded["storage_uri"]
        if uploaded.get("bytes_size") is not None:
            bytes_size = uploaded["bytes_size"]
        if uploaded.get("mime_type"):
            mime_type = uploaded["mime_type"]
    except Exception:  # noqa: BLE001
        pass

    recording = BotRecording(
        session_id=session.id,
        storage_uri=storage_uri,
        mime_type=mime_type,
        duration_seconds=payload.get("duration_seconds"),
        bytes_size=bytes_size,
    )
    db.add(recording)

    transcript = BotTranscript(
        session_id=session.id,
        full_text=payload.get("full_text") or "",
        language=payload.get("language") or "en",
    )
    db.add(transcript)
    await db.flush()

    for seg in payload.get("segments") or []:
        db.add(
            BotTranscriptSegment(
                transcript_id=transcript.id,
                speaker=seg.get("speaker") or "Speaker",
                text=seg.get("text") or "",
                start_ms=int(seg.get("start_ms") or 0),
                end_ms=int(seg.get("end_ms") or 0),
            )
        )
    await db.commit()

    title = (session.metadata_json or {}).get("eventTitle") or "Meeting"
    structured = await build_structured_summary(
        title=title, transcript=transcript.full_text
    )
    note = await _create_notes_from_transcript(
        db,
        session,
        transcript.full_text,
        segments=payload.get("segments") or [],
        structured=structured,
    )

    await _set_status(
        db,
        session,
        BotSessionStatus.completed,
        left_at=datetime.now(timezone.utc),
    )
    await _release_fleet(db, session)

    await create_notification(
        db,
        session.user_id,
        type="bot.completed",
        title="Meeting bot finished",
        body="Transcript, summary, and action items are ready.",
        payload={
            "sessionId": str(session.id),
            "meetingNoteId": str(note.id),
            "status": "completed",
        },
    )

    email_result: dict[str, Any] = {"ok": False, "reason": "skipped"}
    try:
        from app.db.models import User
        from app.services.email_service import send_post_meeting_email

        user_row = (
            await db.execute(select(User).where(User.id == session.user_id))
        ).scalar_one_or_none()
        notif_prefs = ((user_row.preferences_json or {}).get("notifications") if user_row else {}) or {}
        if notif_prefs.get("email") is False or notif_prefs.get("botDone") is False:
            email_result = {"ok": False, "reason": "prefs_disabled"}
        else:
            email_result = await send_post_meeting_email(
                db,
                user_id=session.user_id,
                note=note,
                transcript=transcript.full_text,
                event_id=session.event_id,
                meeting_title=(session.metadata_json or {}).get("eventTitle"),
                structured_summary=structured,
            )
            if email_result.get("ok"):
                await create_notification(
                    db,
                    session.user_id,
                    type="bot.email_sent",
                    title="Meeting notes emailed",
                    body=f"Sent via {email_result.get('via')}",
                    payload={
                        "sessionId": str(session.id),
                        "meetingNoteId": str(note.id),
                        "via": email_result.get("via"),
                    },
                )
    except Exception as exc:  # noqa: BLE001
        email_result = {"ok": False, "error": str(exc)[:300]}

    return {
        "ok": True,
        "sessionId": str(session.id),
        "noteId": str(note.id),
        "status": "completed",
        "email": email_result,
    }


async def find_session_by_recall_bot_id(
    db: AsyncSession, recall_bot_id: str
) -> BotSession | None:
    result = await db.execute(
        select(BotSession).where(
            BotSession.metadata_json["recallBotId"].as_string() == str(recall_bot_id)
        )
    )
    return result.scalar_one_or_none()


async def run_bot_session(ctx: dict, session_id: str) -> dict[str, Any]:
    if not settings.bots_joiner_on():
        return {"ok": False, "reason": "joiner_disabled"}

    async with SessionLocal() as db:
        result = await db.execute(select(BotSession).where(BotSession.id == session_id))
        session = result.scalar_one_or_none()
        if not session:
            return {"ok": False, "reason": "not_found"}
        if session.status == BotSessionStatus.cancelled:
            await _release_fleet(db, session)
            return {"ok": False, "reason": "cancelled"}
        if session.status != BotSessionStatus.queued:
            return {
                "ok": False,
                "reason": "already_started",
                "status": normalize_status(session.status),
            }

        async def on_status(status: BotSessionStatus, **fields: Any) -> None:
            await _set_status(db, session, status, **fields)

        try:
            joiner = get_joiner(session.platform)
            payload = await joiner.join_and_capture(session, on_status=on_status)

            await db.refresh(session)
            if session.status in (BotSessionStatus.completed, BotSessionStatus.done):
                return {"ok": True, "sessionId": session_id, "via": "webhook"}
            if session.status == BotSessionStatus.cancelled:
                await _release_fleet(db, session)
                return {"ok": False, "reason": "cancelled"}

            return await persist_capture_and_finish(db, session, payload)
        except Exception as exc:  # noqa: BLE001
            await db.refresh(session)
            if session.status in (BotSessionStatus.completed, BotSessionStatus.done):
                return {"ok": True, "sessionId": session_id, "via": "webhook"}
            meta = dict(session.metadata_json or {})
            recall_id = meta.get("recallBotId")
            if recall_id:
                try:
                    await recall_client.leave_bot(str(recall_id))
                except Exception:  # noqa: BLE001
                    pass
            session.status = BotSessionStatus.failed
            session.error_message = str(exc)
            session.left_at = datetime.now(timezone.utc)
            await db.commit()
            await _release_fleet(db, session)
            await create_notification(
                db,
                session.user_id,
                type="bot.failed",
                title="Meeting bot failed",
                body=str(exc)[:300],
                payload={"sessionId": str(session.id), "status": "failed"},
            )
            return {"ok": False, "error": str(exc), "status": "failed"}
