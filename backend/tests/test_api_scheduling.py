"""Scheduling, notifications, analytics."""

from datetime import datetime, timedelta, timezone

import pytest


@pytest.mark.asyncio
async def test_scheduling_flow(auth_client):
    parse = await auth_client.post(
        "/api/v1/scheduling/parse-request",
        json={"text": "Schedule team sync tomorrow at 2pm for 30 minutes"},
    )
    assert parse.status_code == 200
    body = parse.json()
    assert body.get("meetingRequestId")
    assert body.get("intent")

    propose = await auth_client.post(
        "/api/v1/scheduling/propose-times",
        json={"durationMinutes": 30},
    )
    assert propose.status_code == 200

    now = datetime.now(timezone.utc)
    avail = await auth_client.get(
        "/api/v1/scheduling/availability",
        params={
            "from": now.isoformat(),
            "to": (now + timedelta(days=1)).isoformat(),
        },
    )
    assert avail.status_code == 200

    fb = await auth_client.post(
        "/api/v1/scheduling/freebusy",
        json={
            "emails": [],
            "start": now.isoformat(),
            "end": (now + timedelta(hours=8)).isoformat(),
        },
    )
    assert fb.status_code == 200


@pytest.mark.asyncio
async def test_scheduling_confirm(auth_client):
    parse = await auth_client.post(
        "/api/v1/scheduling/parse-request",
        json={"text": "Block focus time tomorrow morning 2 hours"},
    )
    mr_id = parse.json()["meetingRequestId"]
    start = datetime.now(timezone.utc) + timedelta(days=1)
    end = start + timedelta(hours=2)
    confirm = await auth_client.post(
        "/api/v1/scheduling/confirm",
        json={
            "meetingRequestId": mr_id,
            "startTime": start.isoformat(),
            "endTime": end.isoformat(),
            "title": "Focus",
            "isFocusBlock": True,
        },
        headers={"Idempotency-Key": "pytest-confirm-1"},
    )
    assert confirm.status_code == 200


@pytest.mark.asyncio
async def test_notifications(auth_client, db_session, test_user):
    from app.services.notifications import create_notification

    n = await create_notification(
        db_session,
        test_user.id,
        type="test",
        title="Hello",
        body="World",
    )
    await db_session.commit()

    lst = await auth_client.get("/api/v1/notifications/")
    assert lst.status_code == 200

    unread = await auth_client.get("/api/v1/notifications/", params={"unread": "true"})
    assert unread.status_code == 200

    read = await auth_client.post(f"/api/v1/notifications/{n.id}/read")
    assert read.status_code == 200

    all_read = await auth_client.post("/api/v1/notifications/read-all")
    assert all_read.status_code == 200


@pytest.mark.asyncio
async def test_analytics(auth_client):
    weekly = await auth_client.get("/api/v1/analytics/weekly")
    assert weekly.status_code == 200

    reqs = await auth_client.get("/api/v1/analytics/meeting-requests")
    assert reqs.status_code == 200

    audit = await auth_client.get("/api/v1/analytics/audit")
    assert audit.status_code == 200

    digest = await auth_client.get("/api/v1/analytics/digest")
    assert digest.status_code == 200

    send = await auth_client.post("/api/v1/analytics/digest/send")
    assert send.status_code == 200
