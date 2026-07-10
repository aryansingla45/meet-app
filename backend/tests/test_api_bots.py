"""Bots, recall webhooks, simulated joiner."""

import uuid

import pytest

from app.db.models import BotSession, BotSessionStatus, MeetingPlatform


@pytest.mark.asyncio
async def test_bot_session_lifecycle(auth_client, db_session, test_user, monkeypatch):
    monkeypatch.setattr("app.services.bot_manager.enqueue_bot_join", lambda *_a, **_k: None)
    monkeypatch.setattr("app.services.bot_manager.asyncio.create_task", lambda *_a: None)

    schedule = await auth_client.post(
        "/api/v1/bots/sessions",
        json={"meetingUrl": "https://meet.google.com/pytest-room"},
        headers={"Idempotency-Key": f"bot-{uuid.uuid4().hex}"},
    )
    assert schedule.status_code == 201
    session = schedule.json()["session"]
    session_id = session["id"]

    fleet = await auth_client.get("/api/v1/bots/fleet")
    assert fleet.status_code == 200

    lst = await auth_client.get("/api/v1/bots/sessions")
    assert lst.status_code == 200

    detail = await auth_client.get(f"/api/v1/bots/sessions/{session_id}")
    assert detail.status_code == 200

    from sqlalchemy import select
    from app.db.models import BotTranscript

    row = (
        await db_session.execute(
            select(BotSession).where(BotSession.id == uuid.UUID(session_id))
        )
    ).scalar_one_or_none()
    if row:
        row.status = BotSessionStatus.completed
        t = BotTranscript(session_id=row.id, full_text="We decided to ship bots.")
        db_session.add(t)
        await db_session.commit()

    ask = await auth_client.post(
        f"/api/v1/bots/sessions/{session_id}/ask",
        json={"question": "What did we decide?"},
    )
    assert ask.status_code == 200

    cancel = await auth_client.post(f"/api/v1/bots/sessions/{session_id}/cancel")
    assert cancel.status_code == 200


@pytest.mark.asyncio
async def test_recall_webhook(auth_client, db_session, test_user):
    session = BotSession(
        user_id=test_user.id,
        platform=MeetingPlatform.simulated,
        meeting_url="https://zoom.us/j/1",
        status=BotSessionStatus.recording,
        metadata_json={"recallBotId": "recall-bot-pytest-1"},
    )
    db_session.add(session)
    await db_session.commit()

    r = await auth_client.post(
        "/api/v1/bots/webhooks/recall",
        json={
            "event": "bot.status_change",
            "data": {"bot": {"id": "recall-bot-pytest-1", "status_changes": []}},
        },
    )
    assert r.status_code == 200
