"""Bot session status normalization and Recall status mapping."""

from __future__ import annotations

from typing import Any

from app.db.models import BotSessionStatus

# Minimal 16:9 black JPEG (camera off / muted presence)
BLANK_JPEG_B64 = (
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wCEAAEBAQEBAQEBAQEBAQEBAQEBAQEB"
    "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEB"
    "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEB"
    "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEB"
    "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEB"
    "AQEBAQEBAQH/wAARCAABAAEDAREAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAb/xAAUEAEA"
    "AAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAAAAX/xAAUEQEAAAAAAAAAAAAAAAAA"
    "AAAA/9oADAMBAAIRAxEAPwCfAAH/2Q=="
)

TERMINAL_STATUSES = {
    BotSessionStatus.completed,
    BotSessionStatus.done,
    BotSessionStatus.failed,
    BotSessionStatus.cancelled,
}

ACTIVE_STATUSES = {
    BotSessionStatus.queued,
    BotSessionStatus.joining,
    BotSessionStatus.waiting_admission,
    BotSessionStatus.connected,
    BotSessionStatus.in_meeting,
    BotSessionStatus.recording,
    BotSessionStatus.transcribing,
    BotSessionStatus.summarizing,
    BotSessionStatus.processing,
}


def normalize_status(status: BotSessionStatus | str | None) -> str:
    raw = status.value if hasattr(status, "value") else str(status or "")
    legacy = {
        "in_meeting": "connected",
        "processing": "summarizing",
        "done": "completed",
    }
    return legacy.get(raw, raw)


def map_recall_status_code(code: str | None) -> BotSessionStatus | None:
    if not code:
        return None
    c = code.lower()
    if any(x in c for x in ("waiting", "lobby", "admission")):
        return BotSessionStatus.waiting_admission
    if any(x in c for x in ("joining", "join")):
        return BotSessionStatus.joining
    if "not_recording" in c and "in_call" in c:
        return BotSessionStatus.connected
    if any(x in c for x in ("recording", "in_call_recording")):
        return BotSessionStatus.recording
    if any(x in c for x in ("transcript", "analysis")):
        return BotSessionStatus.transcribing
    if any(x in c for x in ("in_call", "connected", "active")):
        return BotSessionStatus.connected
    if any(x in c for x in ("done", "ended", "call_ended", "left")):
        return BotSessionStatus.completed
    if any(x in c for x in ("fatal", "failed", "error")):
        return BotSessionStatus.failed
    return None


def recall_bot_create_extras() -> dict[str, Any]:
    """Camera off (static blank frame), silent audio, auto-leave rules."""
    from app.core.config import settings

    return {
        "automatic_video_output": {
            "in_call_not_recording": {"kind": "jpeg", "b64_data": BLANK_JPEG_B64},
            "in_call_recording": {"kind": "jpeg", "b64_data": BLANK_JPEG_B64},
        },
        "automatic_leave": {
            "waiting_room_timeout": settings.bot_waiting_room_timeout_sec,
            "noone_joined_timeout": 600,
            "everyone_left_timeout": 30,
            "in_call_not_recording_timeout": 3600,
            "recording_permission_denied_timeout": 30,
        },
    }


def is_terminal_status(status: BotSessionStatus) -> bool:
    return status in TERMINAL_STATUSES or status in {
        BotSessionStatus.done,
        BotSessionStatus.failed,
        BotSessionStatus.cancelled,
    }
