"""Live sales coach WebSocket: Deepgram multi-speaker STT → RAG suggestions."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import websockets
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.config import settings
from app.core.security import ACCESS_COOKIE, verify_access_token
from app.db.models import User
from app.db.session import SessionLocal
from app.services.coach import looks_like_question, should_coach_for_speaker
from app.services.deepgram_live import deepgram_listen_url, parse_deepgram_message
from app.services.rag import ask as rag_ask

logger = logging.getLogger(__name__)
router = APIRouter(tags=["coach"])

KEEPALIVE_SECONDS = 8
SUGGEST_COOLDOWN_SECONDS = 25


async def _user_from_ws(websocket: WebSocket, token: str | None) -> User | None:
    auth = token or websocket.cookies.get(ACCESS_COOKIE)
    if not auth:
        return None
    try:
        payload = verify_access_token(auth)
    except ValueError:
        return None
    async with SessionLocal() as db:
        result = await db.execute(select(User).where(User.id == payload.get("sub")))
        return result.scalar_one_or_none()


@router.get("/coach/status")
async def coach_status():
    return {
        "deepgram": settings.deepgram_configured(),
        "model": settings.deepgram_model,
        "rag": settings.openai_configured(),
        "streamPath": "/api/v1/coach/stream",
        "audio": {
            "encoding": "linear16",
            "sampleRate": 16000,
            "channels": 1,
            "hint": "Mix meeting tab + mic to PCM16 mono 16kHz; label self speakers",
        },
        "diarization": True,
    }


@router.websocket("/coach/stream")
async def coach_stream(
    websocket: WebSocket,
    token: str | None = Query(default=None),
):
    """
    Protocol (client → server JSON):
      {type: start, encoding?, sampleRate?, channels?, coachAll?, selfSpeakers?: number[]}
      {type: label, speaker: number, role: "self"|"client"|"other", name?}
      {type: ping}
      binary: raw PCM16 (or configured encoding) audio frames

    Server → client JSON:
      {type: ready|transcript|suggestion|error|pong|speaker_map}
    """
    await websocket.accept()
    user = await _user_from_ws(websocket, token)
    if not user:
        await websocket.send_json(
            {"type": "error", "code": "unauthorized", "message": "Auth required"}
        )
        await websocket.close(code=4401)
        return

    if not settings.deepgram_configured():
        await websocket.send_json(
            {
                "type": "error",
                "code": "deepgram_unavailable",
                "message": "Set DEEPGRAM_API_KEY for live multi-speaker coach.",
            }
        )
        await websocket.close(code=1013)
        return

    encoding = "linear16"
    sample_rate = 16000
    channels = 1
    coach_all = False
    self_speakers: set[int] = set()
    speaker_names: dict[int, str] = {}
    recent_questions: dict[str, float] = {}
    transcript_tail: list[str] = []
    dg_ws: Any = None
    suggest_lock = asyncio.Lock()

    async def push(payload: dict[str, Any]) -> None:
        try:
            await websocket.send_json(payload)
        except Exception:  # noqa: BLE001
            pass

    async def maybe_suggest(text: str, speaker: int | None) -> None:
        if not looks_like_question(text):
            return
        if not should_coach_for_speaker(
            speaker, self_speakers=self_speakers, coach_all=coach_all
        ):
            return

        key = text.lower().strip()[:160]
        now = asyncio.get_event_loop().time()
        last = recent_questions.get(key)
        if last and now - last < SUGGEST_COOLDOWN_SECONDS:
            return
        # Also skip near-duplicates of recent keys
        for prev, ts in list(recent_questions.items()):
            if now - ts > SUGGEST_COOLDOWN_SECONDS:
                recent_questions.pop(prev, None)
            elif key in prev or prev in key:
                return
        recent_questions[key] = now

        await push(
            {
                "type": "suggestion_pending",
                "question": text,
                "speaker": speaker,
                "speakerLabel": speaker_names.get(speaker or -1)
                or (f"Speaker {speaker}" if speaker is not None else "Unknown"),
            }
        )

        async with suggest_lock:
            try:
                async with SessionLocal() as db:
                    result = await rag_ask(
                        db,
                        user.id,
                        text,
                        limit=5,
                        extra_context="\n".join(transcript_tail[-12:]),
                    )
                await push(
                    {
                        "type": "suggestion",
                        "question": text,
                        "answer": result.get("answer") or "",
                        "sources": result.get("sources") or [],
                        "engine": result.get("engine"),
                        "speaker": speaker,
                        "speakerLabel": speaker_names.get(speaker or -1)
                        or (
                            f"Speaker {speaker}" if speaker is not None else "Unknown"
                        ),
                    }
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("coach suggestion failed")
                await push(
                    {
                        "type": "error",
                        "code": "suggestion_failed",
                        "message": str(exc)[:300],
                        "question": text,
                    }
                )

    async def dg_reader(dg: Any) -> None:
        try:
            async for message in dg:
                if isinstance(message, bytes):
                    continue
                try:
                    raw = json.loads(message)
                except json.JSONDecodeError:
                    continue
                parsed = parse_deepgram_message(raw)
                if not parsed:
                    continue
                if parsed["type"] == "error":
                    await push(parsed)
                    continue
                if parsed["type"] != "transcript":
                    continue

                text = parsed.get("text") or ""
                speaker = parsed.get("speaker")
                is_final = bool(parsed.get("is_final") or parsed.get("speech_final"))

                await push(
                    {
                        "type": "transcript",
                        "text": text,
                        "speaker": speaker,
                        "speakerLabel": (
                            speaker_names.get(speaker)
                            if speaker is not None
                            else None
                        )
                        or (
                            f"Speaker {speaker}" if speaker is not None else "Unknown"
                        ),
                        "isFinal": is_final,
                        "confidence": parsed.get("confidence"),
                    }
                )

                if is_final and text:
                    label = (
                        speaker_names.get(speaker)
                        if speaker is not None
                        else None
                    ) or (f"S{speaker}" if speaker is not None else "?")
                    transcript_tail.append(f"{label}: {text}")
                    if len(transcript_tail) > 40:
                        del transcript_tail[:-40]
                    asyncio.create_task(maybe_suggest(text, speaker))
        except websockets.exceptions.ConnectionClosed:
            await push(
                {
                    "type": "error",
                    "code": "deepgram_closed",
                    "message": "Deepgram connection closed",
                }
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("deepgram reader error")
            await push({"type": "error", "code": "deepgram_read", "message": str(exc)[:300]})

    async def dg_keepalive(dg: Any) -> None:
        try:
            while True:
                await asyncio.sleep(KEEPALIVE_SECONDS)
                await dg.send(json.dumps({"type": "KeepAlive"}))
        except Exception:  # noqa: BLE001
            return

    await push(
        {
            "type": "ready",
            "userId": str(user.id),
            "engine": "deepgram",
            "model": settings.deepgram_model,
            "diarize": True,
            "awaiting": "start",
        }
    )

    reader_task: asyncio.Task | None = None
    keepalive_task: asyncio.Task | None = None

    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if "bytes" in message and message["bytes"] is not None:
                if dg_ws is None:
                    continue
                try:
                    await dg_ws.send(message["bytes"])
                except Exception:  # noqa: BLE001
                    await push(
                        {
                            "type": "error",
                            "code": "deepgram_send",
                            "message": "Failed to forward audio",
                        }
                    )
                continue

            raw = message.get("text")
            if not raw:
                continue
            try:
                payload: dict[str, Any] = json.loads(raw)
            except json.JSONDecodeError:
                await push({"type": "error", "message": "Invalid JSON control message"})
                continue

            msg_type = (payload.get("type") or "").lower()
            if msg_type == "ping":
                await push({"type": "pong"})
                continue

            if msg_type == "label":
                try:
                    sp = int(payload["speaker"])
                except (KeyError, TypeError, ValueError):
                    await push({"type": "error", "message": "label requires speaker:int"})
                    continue
                role = (payload.get("role") or "client").lower()
                name = payload.get("name")
                if role == "self":
                    self_speakers.add(sp)
                    speaker_names[sp] = name or "You"
                else:
                    self_speakers.discard(sp)
                    speaker_names[sp] = name or (
                        "Client" if role == "client" else f"Speaker {sp}"
                    )
                await push(
                    {
                        "type": "speaker_map",
                        "selfSpeakers": sorted(self_speakers),
                        "names": {str(k): v for k, v in speaker_names.items()},
                    }
                )
                continue

            if msg_type == "start":
                if dg_ws is not None:
                    await push({"type": "error", "message": "Already started"})
                    continue
                encoding = payload.get("encoding") or encoding
                sample_rate = int(payload.get("sampleRate") or sample_rate)
                channels = int(payload.get("channels") or channels)
                coach_all = bool(payload.get("coachAll", False))
                for s in payload.get("selfSpeakers") or []:
                    try:
                        self_speakers.add(int(s))
                        speaker_names.setdefault(int(s), "You")
                    except (TypeError, ValueError):
                        pass

                url = deepgram_listen_url(
                    encoding=encoding,
                    sample_rate=sample_rate,
                    channels=channels,
                )
                try:
                    try:
                        dg_ws = await websockets.connect(
                            url,
                            additional_headers={
                                "Authorization": f"Token {settings.deepgram_api_key}"
                            },
                            max_size=8 * 1024 * 1024,
                            ping_interval=20,
                        )
                    except TypeError:
                        # Older websockets used extra_headers
                        dg_ws = await websockets.connect(
                            url,
                            extra_headers={
                                "Authorization": f"Token {settings.deepgram_api_key}"
                            },
                            max_size=8 * 1024 * 1024,
                            ping_interval=20,
                        )
                except Exception as exc:  # noqa: BLE001
                    await push(
                        {
                            "type": "error",
                            "code": "deepgram_connect",
                            "message": str(exc)[:300],
                        }
                    )
                    continue

                reader_task = asyncio.create_task(dg_reader(dg_ws))
                keepalive_task = asyncio.create_task(dg_keepalive(dg_ws))
                await push(
                    {
                        "type": "started",
                        "encoding": encoding,
                        "sampleRate": sample_rate,
                        "channels": channels,
                        "coachAll": coach_all,
                        "selfSpeakers": sorted(self_speakers),
                    }
                )
                continue

            if msg_type == "end":
                if dg_ws is not None:
                    try:
                        await dg_ws.send(json.dumps({"type": "CloseStream"}))
                    except Exception:  # noqa: BLE001
                        pass
                    await dg_ws.close()
                    dg_ws = None
                await push({"type": "ended"})
                continue

            await push({"type": "error", "message": f"Unknown type: {msg_type}"})
    except WebSocketDisconnect:
        pass
    finally:
        for task in (reader_task, keepalive_task):
            if task:
                task.cancel()
        if dg_ws is not None:
            try:
                await dg_ws.close()
            except Exception:  # noqa: BLE001
                pass
