"""Health, root redirect, and public status endpoints."""

import pytest


@pytest.mark.asyncio
async def test_api_index(client):
    r = await client.get("/api/v1/")
    assert r.status_code == 200
    assert r.json()["name"] == "meet-api"


@pytest.mark.asyncio
async def test_health(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_ready(client):
    r = await client.get("/api/v1/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["database"] is True
    assert body["redis"] is True


@pytest.mark.asyncio
async def test_metrics(client):
    r = await client.get("/api/v1/metrics")
    assert r.status_code == 200
    assert "meet_up" in r.text


@pytest.mark.asyncio
async def test_root_redirect(client):
    r = await client.get("/", follow_redirects=False)
    assert r.status_code in (301, 302, 307, 308)


@pytest.mark.asyncio
async def test_auth_status(client):
    r = await client.get("/api/v1/auth/status")
    assert r.status_code == 200
    assert "googleConfigured" in r.json()


@pytest.mark.asyncio
async def test_bots_status(client):
    r = await client.get("/api/v1/bots/status")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_voice_status(client):
    r = await client.get("/api/v1/voice/status")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_coach_status(client):
    r = await client.get("/api/v1/coach/status")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_slack_status(client):
    r = await client.get("/api/v1/slack/status")
    assert r.status_code == 200
