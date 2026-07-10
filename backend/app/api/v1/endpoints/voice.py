import base64
import time
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, File, UploadFile
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import ParseRequestBody, SpeakBody
from app.core.config import settings
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import MeetingRequest, MeetingRequestStatus, User
from app.db.session import get_db
from app.services.conflicts import find_conflicts_for_user
from app.services.nlu import parse_scheduling_request
from app.services.propose import propose_times
from app.services.serializers import serialize_event

router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/status")
async def voice_status():
    return {
        "whisper": settings.openai_configured(),
        "streaming": settings.openai_configured(),
        "streamPath": "/api/v1/voice/stream",
        "elevenLabs": settings.elevenlabs_configured(),
        "browserFallback": True,
        "vadHint": "Client should gate frames with Web Audio energy threshold before send",
    }


@router.post("/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    if not settings.openai_configured():
        raise AppError(
            503,
            "whisper_unavailable",
            "OPENAI_API_KEY not set. Use browser speech recognition instead.",
        )
    data = await audio.read()
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    result = await client.audio.transcriptions.create(
        model="whisper-1",
        file=(audio.filename or "audio.webm", data, audio.content_type or "audio/webm"),
    )
    return {"text": result.text, "engine": "whisper"}


@router.post("/speak")
async def speak(body: SpeakBody, user: User = Depends(get_current_user)):
    if not settings.elevenlabs_configured():
        return {"engine": "browser", "text": body.text, "audioBase64": None}

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{settings.elevenlabs_voice_id}",
            headers={
                "xi-api-key": settings.elevenlabs_api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json={"text": body.text, "model_id": "eleven_monolingual_v1"},
        )
    if response.status_code >= 400:
        raise AppError(502, "tts_failed", "ElevenLabs TTS failed")
    return {
        "engine": "elevenlabs",
        "text": body.text,
        "audioBase64": base64.b64encode(response.content).decode("ascii"),
        "mimeType": "audio/mpeg",
    }


@router.post("/parse")
async def voice_parse(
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
                db, user.id, duration_minutes=intent.get("durationMinutes") or 30
            )
    else:
        proposals = await propose_times(
            db, user.id, duration_minutes=intent.get("durationMinutes") or 30
        )

    title = intent.get("title") or "Meeting"
    confirmation = f"Got it — {title}."
    if proposals:
        confirmation += f" I found {len(proposals)} open slot(s)."

    return {
        "meetingRequestId": str(mr.id),
        "intent": intent,
        "conflicts": [serialize_event(c) for c in conflicts],
        "proposals": proposals,
        "confirmation": confirmation,
    }
