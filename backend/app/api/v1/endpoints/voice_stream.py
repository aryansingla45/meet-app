"""Streaming speech transcription over WebSocket."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from openai import AsyncOpenAI
from sqlalchemy import select

from app.core.config import settings
from app.core.security import ACCESS_COOKIE, verify_access_token
from app.db.models import User
from app.db.session import SessionLocal

router = APIRouter(tags=["voice"])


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


async def _transcribe_buffer(audio: bytes, mime: str = "audio/webm") -> str:
    if not settings.openai_configured():
        raise RuntimeError("OPENAI_API_KEY required for streaming STT")
    if len(audio) < 64:
        return ""
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    ext = "webm" if "webm" in mime else "wav" if "wav" in mime else "ogg"
    result = await client.audio.transcriptions.create(
        model="whisper-1",
        file=(f"chunk.{ext}", audio, mime),
    )
    return (result.text or "").strip()


@router.websocket("/voice/stream")
async def voice_stream(
    websocket: WebSocket,
    token: str | None = Query(default=None),
):
    """
    Streaming STT protocol:
      client JSON: {type: start|commit|end|ask, mimeType?}
      client binary: audio frames
      server JSON: {type: ready|partial|final|error|pong, text?}
    """
    await websocket.accept()
    user = await _user_from_ws(websocket, token)
    if not user:
        await websocket.send_json(
            {"type": "error", "code": "unauthorized", "message": "Auth required"}
        )
        await websocket.close(code=4401)
        return

    if not settings.openai_configured():
        await websocket.send_json(
            {
                "type": "error",
                "code": "whisper_unavailable",
                "message": "Set OPENAI_API_KEY for streaming STT, or use browser speech.",
            }
        )
        await websocket.close(code=1013)
        return

    buffer = bytearray()
    mime = "audio/webm"
    await websocket.send_json(
        {"type": "ready", "userId": str(user.id), "engine": "whisper"}
    )

    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if "bytes" in message and message["bytes"] is not None:
                buffer.extend(message["bytes"])
                continue

            raw = message.get("text")
            if not raw:
                continue
            try:
                payload: dict[str, Any] = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json(
                    {"type": "error", "message": "Invalid JSON control message"}
                )
                continue

            msg_type = (payload.get("type") or "").lower()
            if msg_type == "start":
                buffer.clear()
                mime = payload.get("mimeType") or mime
                await websocket.send_json({"type": "pong", "event": "started"})
            elif msg_type == "commit":
                text = await _transcribe_buffer(bytes(buffer), mime)
                await websocket.send_json({"type": "partial", "text": text})
            elif msg_type == "end":
                text = await _transcribe_buffer(bytes(buffer), mime)
                buffer.clear()
                await websocket.send_json({"type": "final", "text": text})
            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})
            else:
                await websocket.send_json(
                    {"type": "error", "message": f"Unknown type: {msg_type}"}
                )
    except WebSocketDisconnect:
        return
    except Exception as exc:  # noqa: BLE001
        try:
            await websocket.send_json({"type": "error", "message": str(exc)[:300]})
        except Exception:  # noqa: BLE001
            pass
