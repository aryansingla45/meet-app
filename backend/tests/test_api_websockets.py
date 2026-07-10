"""WebSocket endpoints (voice + coach)."""

import pytest

from app.core.security import sign_access_token


@pytest.mark.asyncio
async def test_voice_stream_unauthorized(client):
    with pytest.raises(Exception):
        async with client.websocket_connect("/api/v1/voice/stream") as ws:
            await ws.receive_json()


@pytest.mark.asyncio
async def test_voice_stream_whisper_unavailable(client, test_user, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.endpoints.voice_stream.settings.openai_configured",
        lambda: False,
    )
    token = sign_access_token(str(test_user.id), test_user.email)
    async with client.websocket_connect(
        f"/api/v1/voice/stream?token={token}"
    ) as ws:
        msg = await ws.receive_json()
        assert msg.get("type") == "error"


@pytest.mark.asyncio
async def test_coach_stream_deepgram_unavailable(client, test_user, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.endpoints.coach_stream.settings.deepgram_configured",
        lambda: False,
    )
    token = sign_access_token(str(test_user.id), test_user.email)
    async with client.websocket_connect(
        f"/api/v1/coach/stream?token={token}"
    ) as ws:
        msg = await ws.receive_json()
        assert msg.get("type") == "error"


@pytest.mark.asyncio
async def test_coach_stream_ready(client, test_user, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.endpoints.coach_stream.settings.deepgram_configured",
        lambda: True,
    )
    token = sign_access_token(str(test_user.id), test_user.email)
    async with client.websocket_connect(
        f"/api/v1/coach/stream?token={token}"
    ) as ws:
        msg = await ws.receive_json()
        assert msg.get("type") == "ready"
        await ws.send_json({"type": "ping"})
        pong = await ws.receive_json()
        assert pong.get("type") == "pong"
