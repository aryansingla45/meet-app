"""Recall.ai meeting-bot client (live Zoom / Meet / Teams join)."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings
from app.services.bot_lifecycle import recall_bot_create_extras


def recall_base_url() -> str:
    region = (settings.recall_region or "us-west-2").strip()
    return f"https://{region}.recall.ai/api/v1"


def _headers() -> dict[str, str]:
    if not settings.recall_api_key:
        raise RuntimeError("RECALL_API_KEY not set")
    return {
        "Authorization": f"Token {settings.recall_api_key}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


async def create_bot(
    *,
    meeting_url: str,
    bot_name: str = "Meet Assistant",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "meeting_url": meeting_url,
        "bot_name": bot_name[:100],
        "recording_config": {
            "transcript": {
                "provider": {
                    "recallai_streaming": {
                        "mode": "prioritize_accuracy",
                        "language_code": "auto",
                    }
                }
            }
        },
    }
    if metadata:
        payload["metadata"] = metadata

    payload.update(recall_bot_create_extras())

    webhook = (settings.api_url or "").rstrip("/")
    if webhook and not webhook.startswith("http://localhost"):
        payload["recording_config"]["realtime_endpoints"] = [
            {
                "type": "webhook",
                "url": f"{webhook}/api/v1/bots/webhooks/recall",
                "events": ["transcript.data"],
            }
        ]

    async with httpx.AsyncClient(timeout=60) as client:
        res = await client.post(
            f"{recall_base_url()}/bot/",
            headers=_headers(),
            json=payload,
        )
        if res.status_code >= 400:
            raise RuntimeError(f"Recall create bot failed ({res.status_code}): {res.text[:500]}")
        return res.json()


async def get_bot(bot_id: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as client:
        res = await client.get(
            f"{recall_base_url()}/bot/{bot_id}/",
            headers=_headers(),
        )
        if res.status_code >= 400:
            raise RuntimeError(f"Recall get bot failed ({res.status_code}): {res.text[:500]}")
        return res.json()


async def leave_bot(bot_id: str) -> None:
    async with httpx.AsyncClient(timeout=30) as client:
        await client.post(
            f"{recall_base_url()}/bot/{bot_id}/leave_call/",
            headers=_headers(),
        )


def latest_status_code(bot: dict[str, Any]) -> str | None:
    changes = bot.get("status_changes") or []
    if not changes:
        return None
    last = changes[-1]
    return (last.get("code") or last.get("status") or "").lower() or None


def is_terminal_status(code: str | None) -> bool:
    if not code:
        return False
    done = {
        "done",
        "call_ended",
        "recording_done",
        "analysis_done",
        "fatal",
        "failed",
        "left",
    }
    return any(token in code.lower() for token in done)


def is_waiting_room(code: str | None) -> bool:
    if not code:
        return False
    c = code.lower()
    return any(x in c for x in ("waiting", "lobby", "admission"))


def is_in_call(code: str | None) -> bool:
    if not code:
        return False
    c = code.lower()
    return "in_call" in c or "recording" in c


def is_recoverable_disconnect(code: str | None) -> bool:
    if not code:
        return False
    c = code.lower()
    return any(x in c for x in ("disconnected", "reconnect", "dropped", "timeout")) and not is_terminal_status(c)


def is_failed_status(code: str | None) -> bool:
    if not code:
        return False
    return any(token in code for token in ("fatal", "failed", "error"))


async def download_json(url: str) -> Any:
    async with httpx.AsyncClient(timeout=60) as client:
        res = await client.get(url)
        res.raise_for_status()
        return res.json()


async def extract_transcript_payload(bot: dict[str, Any]) -> dict[str, Any]:
    """Normalize Recall bot/recording payload into our joiner shape."""
    segments: list[dict[str, Any]] = []
    full_parts: list[str] = []
    storage_uri: str | None = None
    duration: int | None = None

    recordings = bot.get("recordings") or []
    for recording in recordings:
        media = (recording.get("media_shortcuts") or {}) if isinstance(recording, dict) else {}
        video = media.get("video_mixed") or media.get("video_mixed_mp4") or {}
        if isinstance(video, dict):
            data = video.get("data") or {}
            storage_uri = data.get("download_url") or storage_uri
        transcript_shortcut = media.get("transcript") or {}
        if isinstance(transcript_shortcut, dict):
            data = transcript_shortcut.get("data") or {}
            download_url = data.get("download_url")
            if download_url:
                raw = await download_json(download_url)
                parsed = _parse_transcript_json(raw)
                segments.extend(parsed["segments"])
                full_parts.append(parsed["full_text"])

    # Legacy / alternate shapes
    if not segments and isinstance(bot.get("transcript"), list):
        parsed = _parse_transcript_json(bot["transcript"])
        segments = parsed["segments"]
        full_parts = [parsed["full_text"]]

    full_text = "\n".join(p for p in full_parts if p).strip()
    if not full_text and segments:
        full_text = "\n".join(f"{s['speaker']}: {s['text']}" for s in segments)

    if not full_text:
        full_text = "(No transcript returned by Recall yet.)"

    return {
        "storage_uri": storage_uri or f"recall://bot/{bot.get('id')}",
        "mime_type": "video/mp4",
        "duration_seconds": duration,
        "bytes_size": None,
        "language": "en",
        "full_text": full_text,
        "segments": segments,
        "recall_bot_id": bot.get("id"),
    }


def _parse_transcript_json(raw: Any) -> dict[str, Any]:
    segments: list[dict[str, Any]] = []
    if isinstance(raw, dict) and "results" in raw:
        raw = raw["results"]
    if not isinstance(raw, list):
        text = str(raw)
        return {
            "full_text": text,
            "segments": [{"speaker": "Speaker", "text": text, "start_ms": 0, "end_ms": 0}],
        }

    for item in raw:
        if not isinstance(item, dict):
            continue
        speaker_raw = item.get("speaker")
        if isinstance(speaker_raw, dict):
            speaker = speaker_raw.get("name")
        else:
            speaker = speaker_raw
        participant = item.get("participant")
        if not speaker and isinstance(participant, dict):
            speaker = participant.get("name")
        speaker = speaker or "Speaker"
        words = item.get("words") or []
        if words and isinstance(words, list):
            text = " ".join(
                (w.get("text") or w.get("word") or "").strip()
                for w in words
                if isinstance(w, dict)
            ).strip()
            start_ms = int((words[0].get("start_timestamp") or words[0].get("start") or 0) * 1000) if isinstance(words[0], dict) else 0
            end_ms = int((words[-1].get("end_timestamp") or words[-1].get("end") or 0) * 1000) if isinstance(words[-1], dict) else start_ms
        else:
            text = (item.get("text") or item.get("transcript") or "").strip()
            start_ms = int(item.get("start_ms") or (item.get("start") or 0) * 1000)
            end_ms = int(item.get("end_ms") or (item.get("end") or 0) * 1000)
        if text:
            segments.append(
                {
                    "speaker": str(speaker),
                    "text": text,
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                }
            )

    full_text = "\n".join(f"{s['speaker']}: {s['text']}" for s in segments)
    return {"full_text": full_text, "segments": segments}
