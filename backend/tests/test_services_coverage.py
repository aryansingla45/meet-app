"""Direct service-layer tests for coverage gaps."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.errors import AppError
from app.core.security import decrypt_secret, encrypt_secret, hash_password, verify_password
from app.db.models import BotSession, BotSessionStatus, MeetingPlatform, User
from app.services.bot_lifecycle import (
    map_recall_status_code,
    normalize_status,
    recall_bot_create_extras,
)
from app.services.coach import looks_like_question, should_coach_for_speaker
from app.services.conversation_router import route_message
from app.services.deepgram_live import deepgram_listen_url, parse_deepgram_message
from app.services.email_verification import assert_email_verified, is_email_verified
from app.services.meeting_summary import build_structured_summary, format_summary_markdown
from app.services.recall_client import (
    is_failed_status,
    is_in_call,
    is_terminal_status,
    is_waiting_room,
    latest_status_code,
)
from app.services.serializers import serialize_user


def test_security_roundtrip():
    plain = "secret-token-value"
    enc = encrypt_secret(plain)
    assert decrypt_secret(enc) == plain
    pw = hash_password("password123")
    assert verify_password("password123", pw)


def test_app_error():
    err = AppError(400, "bad", "msg")
    assert err.status_code == 400


@pytest.mark.asyncio
async def test_conversation_router():
    r = await route_message("schedule meeting tomorrow")
    assert r["action"] in ("schedule", "parse", "unknown")
    r2 = await route_message("ask what did we decide")
    assert r2["action"] == "ask_notes"


def test_recall_status_helpers():
    bot = {"status_changes": [{"code": "in_waiting_room"}]}
    assert latest_status_code(bot) == "in_waiting_room"
    assert is_waiting_room("in_waiting_room")
    assert is_in_call("in_call_recording")
    assert is_terminal_status("call_ended")
    assert is_failed_status("fatal_error")


def test_recall_bot_create_extras():
    extras = recall_bot_create_extras()
    assert "automatic_video_output" in extras
    assert "automatic_leave" in extras


def test_deepgram_listen_url():
    url = deepgram_listen_url()
    assert "deepgram.com" in url
    assert "diarize=true" in url


def test_parse_deepgram_message():
    parsed = parse_deepgram_message(
        {
            "type": "Results",
            "is_final": True,
            "channel": {
                "alternatives": [
                    {
                        "transcript": "What is pricing?",
                        "words": [{"speaker": 0, "word": "What"}],
                    }
                ]
            },
        }
    )
    assert parsed["type"] == "transcript"


@pytest.mark.asyncio
async def test_meeting_summary_fallback():
    data = await build_structured_summary(title="T", transcript="Action item: ship")
    md = format_summary_markdown("T", data)
    assert "T" in md


def test_email_verification_assert():
    user = User(email="a@b.c", password_hash="x")
    with pytest.raises(AppError):
        assert_email_verified(user)
    user.email_verified_at = datetime.now(timezone.utc)
    assert is_email_verified(user)
    assert_email_verified(user)


def test_serialize_user():
    u = User(
        email="s@t.c",
        name="S",
        timezone="UTC",
        email_verified_at=datetime.now(timezone.utc),
    )
    out = serialize_user(u)
    assert out["emailVerified"] is True


@pytest.mark.asyncio
async def test_bot_joiner_simulated(db_session, test_user):
    from app.services.bot_joiner import SimulatedJoiner, persist_capture_and_finish

    session = BotSession(
        user_id=test_user.id,
        platform=MeetingPlatform.simulated,
        meeting_url="https://meet.google.com/x",
        status=BotSessionStatus.queued,
        metadata_json={},
    )
    db_session.add(session)
    await db_session.commit()
    await db_session.refresh(session)

    joiner = SimulatedJoiner()
    statuses: list[str] = []

    async def on_status(st, **_k):
        statuses.append(st.value if hasattr(st, "value") else str(st))

    payload = await joiner.join_and_capture(session, on_status=on_status)
    assert payload.get("full_text")
    assert len(statuses) >= 3

    result = await persist_capture_and_finish(db_session, session, payload)
    assert result["ok"] is True


@pytest.mark.asyncio
async def test_recall_client_create_bot_mock():
    from app.services import recall_client

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"id": "bot-1"}
    mock_resp.text = ""

    with patch("app.services.recall_client.settings.recall_api_key", "test-key"):
        with patch("httpx.AsyncClient") as mock_client:
            inst = AsyncMock()
            inst.post = AsyncMock(return_value=mock_resp)
            inst.__aenter__ = AsyncMock(return_value=inst)
            inst.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = inst
            bot = await recall_client.create_bot(meeting_url="https://zoom.us/j/1")
            assert bot["id"] == "bot-1"


def test_map_recall_and_coach():
    from app.db.models import BotSessionStatus

    assert map_recall_status_code("in_waiting_room") == BotSessionStatus.waiting_admission
    assert normalize_status("done") == "completed"
    assert looks_like_question("What is the price?")
    assert should_coach_for_speaker(1, self_speakers={0}, coach_all=False)
