"""Auth endpoints: register, login, dev-login, verify, me."""

from datetime import datetime, timezone

import pytest

from app.core.security import hash_password
from app.db.models import User
from app.services.email_verification import issue_verification_token, verify_email_token


@pytest.mark.asyncio
async def test_dev_login(client):
    r = await client.post("/api/v1/auth/dev-login")
    assert r.status_code == 200
    assert r.json()["user"]["email"] == "demo@meet.app"


@pytest.mark.asyncio
async def test_register_and_login(client, db_session):
    email = "newuser@pytest.local"
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "name": "New"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body.get("needsVerification") or body.get("accessToken")

    user = (
        await db_session.execute(
            __import__("sqlalchemy").select(User).where(User.email == email)
        )
    ).scalar_one()
    user.email_verified_at = datetime.now(timezone.utc)
    await db_session.commit()

    r2 = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert r2.status_code == 200
    assert r2.json()["accessToken"]


@pytest.mark.asyncio
async def test_login_invalid(client):
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@pytest.local", "password": "wrongpass1"},
    )
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_auth_me(auth_client):
    r = await auth_client.get("/api/v1/auth/me")
    assert r.status_code == 200
    assert r.json()["user"]["email"]


@pytest.mark.asyncio
async def test_logout(client):
    await client.post("/api/v1/auth/dev-login")
    r = await client.post("/api/v1/auth/logout")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_resend_verification(client, db_session):
    user = User(
        email="unverified@pytest.local",
        password_hash=hash_password("password123"),
        name="U",
    )
    db_session.add(user)
    await db_session.commit()
    r = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "unverified@pytest.local"},
    )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_verify_email_token(client, db_session):
    user = User(
        email="verifyme@pytest.local",
        password_hash=hash_password("password123"),
        name="V",
    )
    db_session.add(user)
    await db_session.commit()
    token = await issue_verification_token(db_session, user)
    r = await client.get(f"/api/v1/auth/verify-email?token={token}", follow_redirects=False)
    assert r.status_code == 302
    await db_session.refresh(user)
    assert user.email_verified_at is not None


@pytest.mark.asyncio
async def test_unauthorized_me(client):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401
