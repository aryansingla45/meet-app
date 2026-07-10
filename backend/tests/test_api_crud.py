"""Events, calendars, users CRUD."""

from datetime import datetime, timedelta, timezone

import pytest


@pytest.mark.asyncio
async def test_users_me_patch(auth_client):
    r = await auth_client.patch("/api/v1/users/me", json={"name": "Updated Name"})
    assert r.status_code == 200
    assert r.json()["user"]["name"] == "Updated Name"


@pytest.mark.asyncio
async def test_users_preferences(auth_client):
    r = await auth_client.patch(
        "/api/v1/users/me/preferences",
        json={"maxMeetingsPerDay": 6, "focusBlocksEnabled": True},
    )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_notification_preferences(auth_client):
    g = await auth_client.get("/api/v1/users/me/notification-preferences")
    assert g.status_code == 200
    p = await auth_client.put(
        "/api/v1/users/me/notification-preferences",
        json={"inApp": True, "email": False},
    )
    assert p.status_code == 200


@pytest.mark.asyncio
async def test_mfa_flow(auth_client):
    setup = await auth_client.post("/api/v1/users/me/mfa/setup")
    assert setup.status_code == 200
    secret = setup.json().get("secret")
    assert secret
    from app.services.mfa import _hotp
    from datetime import datetime, timezone

    counter = int(datetime.now(timezone.utc).timestamp()) // 30
    code = _hotp(secret, counter)
    en = await auth_client.post("/api/v1/users/me/mfa/enable", json={"code": code})
    assert en.status_code == 200
    st = await auth_client.get("/api/v1/users/me/mfa/status")
    assert st.json().get("enabled") is True


@pytest.mark.asyncio
async def test_users_export(auth_client):
    r = await auth_client.get("/api/v1/users/me/export")
    assert r.status_code == 200
    assert "user" in r.json()


@pytest.mark.asyncio
async def test_list_calendars(auth_client):
    r = await auth_client.get("/api/v1/calendars/")
    assert r.status_code == 200
    assert len(r.json()["calendars"]) >= 1


@pytest.mark.asyncio
async def test_calendar_email_status(auth_client):
    r = await auth_client.get("/api/v1/calendars/email-status")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_calendar_patch_and_sync(auth_client, monkeypatch):
    cals = (await auth_client.get("/api/v1/calendars/")).json()["calendars"]
    cal_id = cals[0]["id"]
    monkeypatch.setattr(
        "app.api.v1.endpoints.calendars.enqueue_calendar_sync",
        lambda *_a, **_k: None,
    )
    p = await auth_client.patch(
        f"/api/v1/calendars/{cal_id}",
        json={"syncEnabled": False, "name": "Renamed"},
    )
    assert p.status_code == 200
    s = await auth_client.post(f"/api/v1/calendars/{cal_id}/sync")
    assert s.status_code == 200


@pytest.mark.asyncio
async def test_google_webhook(auth_client, db_session, test_user):
    from sqlalchemy import select
    from app.db.models import Calendar

    cal = (
        await db_session.execute(
            select(Calendar).where(Calendar.user_id == test_user.id)
        )
    ).scalar_one()
    cal.webhook_client_state = "test-token"
    await db_session.commit()
    r = await auth_client.post(
        "/api/v1/calendars/webhooks/google",
        headers={
            "X-Goog-Channel-ID": "ch1",
            "X-Goog-Resource-State": "sync",
            "X-Goog-Channel-Token": "test-token",
        },
    )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_outlook_webhook_validation(auth_client):
    r = await auth_client.post(
        "/api/v1/calendars/webhooks/outlook?validationToken=abc123",
    )
    assert r.status_code == 200
    assert r.text == "abc123"


@pytest.mark.asyncio
async def test_events_crud(auth_client, sample_event):
    start = datetime.now(timezone.utc) + timedelta(days=2)
    end = start + timedelta(hours=1)
    create = await auth_client.post(
        "/api/v1/events/",
        json={
            "title": "API Test Event",
            "startTime": start.isoformat(),
            "endTime": end.isoformat(),
        },
    )
    assert create.status_code == 201
    event_id = create.json()["id"]

    lst = await auth_client.get("/api/v1/events/")
    assert lst.status_code == 200

    patch = await auth_client.patch(
        f"/api/v1/events/{event_id}",
        json={"title": "Patched"},
    )
    assert patch.status_code == 200

    conf = await auth_client.get(f"/api/v1/events/{event_id}/conflicts")
    assert conf.status_code == 200

    resched = await auth_client.post(
        f"/api/v1/events/{event_id}/reschedule",
        json={
            "startTime": (start + timedelta(hours=2)).isoformat(),
            "endTime": (end + timedelta(hours=2)).isoformat(),
        },
    )
    assert resched.status_code == 200

    delete = await auth_client.delete(f"/api/v1/events/{event_id}")
    assert delete.status_code == 200
