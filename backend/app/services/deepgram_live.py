"""Deepgram live listen URL + result parsing (multi-speaker diarization)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from app.core.config import settings
from app.services.coach import majority_speaker


def deepgram_listen_url(
    *,
    encoding: str = "linear16",
    sample_rate: int = 16000,
    channels: int = 1,
) -> str:
    params = {
        "model": settings.deepgram_model or "nova-2",
        "encoding": encoding,
        "sample_rate": str(sample_rate),
        "channels": str(channels),
        "punctuate": "true",
        "smart_format": "true",
        "diarize": "true",
        "interim_results": "true",
        "utterance_end_ms": "1200",
        "vad_events": "true",
        "endpointing": "300",
    }
    return f"wss://api.deepgram.com/v1/listen?{urlencode(params)}"


def parse_deepgram_message(raw: dict[str, Any]) -> dict[str, Any] | None:
    """
    Normalize a Deepgram WS JSON message into coach events.

    Returns one of:
      {type: transcript, text, speaker, is_final, speech_final, words}
      {type: utterance_end}
      {type: metadata, ...}
      None if ignore
    """
    msg_type = (raw.get("type") or "").strip()

    if msg_type == "UtteranceEnd":
        return {"type": "utterance_end"}

    if msg_type == "Metadata":
        return {"type": "metadata", "request_id": raw.get("request_id")}

    if msg_type and msg_type not in {"Results", "results"}:
        # SpeechStarted, Error handled by caller via type field
        if msg_type.lower() == "error":
            return {
                "type": "error",
                "message": str(raw.get("message") or raw.get("description") or raw)[:400],
            }
        return {"type": "event", "name": msg_type}

    channel = raw.get("channel") or {}
    alts = channel.get("alternatives") or []
    if not alts:
        return None
    alt = alts[0]
    text = (alt.get("transcript") or "").strip()
    words = alt.get("words") or []
    if not text and not raw.get("is_final"):
        return None

    return {
        "type": "transcript",
        "text": text,
        "speaker": majority_speaker(words),
        "is_final": bool(raw.get("is_final")),
        "speech_final": bool(raw.get("speech_final")),
        "words": words,
        "confidence": alt.get("confidence"),
    }
