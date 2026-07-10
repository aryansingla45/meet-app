"""Shared pytest fixtures for API and service tests."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

os.environ.setdefault(
    "DATABASE_URL",
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql://meet:meet@localhost:5433/meet_app_test",
    ),
)
os.environ.setdefault("REDIS_URL", os.environ.get("TEST_REDIS_URL", "redis://localhost:6381/15"))
os.environ.setdefault("JWT_SECRET", "pytest-jwt-secret-key-32-chars-min!!")
os.environ.setdefault("TOKEN_ENCRYPTION_KEY", "0123456789abcdef0123456789abcdef")
os.environ.setdefault("NODE_ENV", "development")
os.environ.setdefault("REQUIRE_EMAIL_VERIFICATION", "false")
os.environ.setdefault("RUN_WORKERS", "false")
os.environ.setdefault("EMAIL_ENABLED", "false")
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "0")
os.environ.setdefault("BOT_JOINER_MODE", "simulated")

from app.core.config import settings  # noqa: E402
from app.core.security import sign_access_token  # noqa: E402
from app.db.models import (  # noqa: E402
    Calendar,
    CalendarProvider,
    Event,
    SchedulingPreferences,
    User,
)
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.redis_client import get_redis  # noqa: E402

_TABLE_NAMES = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))


def _ensure_test_database() -> None:
    try:
        import psycopg2
    except ImportError:
        return
    if "/meet_app_test" not in os.environ.get("DATABASE_URL", ""):
        return
    admin = os.environ["DATABASE_URL"].rsplit("/", 1)[0] + "/postgres"
    try:
        conn = psycopg2.connect(admin)
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM pg_database WHERE datname = 'meet_app_test'")
        if not cur.fetchone():
            cur.execute("CREATE DATABASE meet_app_test")
        cur.close()
        conn.close()
    except Exception:
        pass


def _sync_init_schema() -> None:
    sync_url = settings.database_url
    engine = create_engine(sync_url, poolclass=NullPool)
    try:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()


_ensure_test_database()


@pytest.fixture(scope="session")
def _db_schema_ready() -> None:
    _sync_init_schema()


@pytest_asyncio.fixture
async def test_engine(_db_schema_ready):
    engine = create_async_engine(
        settings.async_database_url,
        echo=False,
        poolclass=NullPool,
    )
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def session_factory(test_engine):
    return async_sessionmaker(test_engine, expire_on_commit=False)


@pytest_asyncio.fixture(autouse=True)
async def _clean_tables(test_engine):
    if _TABLE_NAMES:
        async with test_engine.connect() as conn:
            await conn.execute(text(f"TRUNCATE {_TABLE_NAMES} RESTART IDENTITY CASCADE"))
            await conn.commit()
    yield


@pytest_asyncio.fixture
async def db_session(session_factory) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session


_redis_by_loop: dict[int, Any] = {}


@pytest_asyncio.fixture
async def fake_redis(monkeypatch):
    import fakeredis.aioredis

    async def _get_redis():
        loop = asyncio.get_running_loop()
        key = id(loop)
        redis = _redis_by_loop.get(key)
        if redis is None:
            redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
            _redis_by_loop[key] = redis
        return redis

    monkeypatch.setattr("app.services.redis_client.get_redis", _get_redis)
    monkeypatch.setattr("app.services.redis_client._redis", None)
    monkeypatch.setattr("app.core.rate_limit.get_redis", _get_redis)
    monkeypatch.setattr("app.api.v1.endpoints.health.get_redis", _get_redis)
    redis = await _get_redis()
    yield redis
    await redis.flushall()


@pytest_asyncio.fixture
async def client(
    db_session, session_factory, fake_redis, monkeypatch
) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db_session

    async def override_redis():
        return await get_redis()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_redis
    monkeypatch.setattr("app.db.session.SessionLocal", session_factory)

    monkeypatch.setattr("app.services.bot_manager.asyncio.create_task", lambda coro: None)
    monkeypatch.setattr("app.workers.queue.enqueue_calendar_sync", lambda *_a, **_k: None)
    monkeypatch.setattr("app.workers.queue.enqueue_bot_join", lambda *_a, **_k: None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    user = User(
        email=f"test-{uuid.uuid4().hex[:8]}@pytest.local",
        password_hash=None,
        name="Pytest User",
        timezone="UTC",
        email_verified_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    await db_session.flush()
    db_session.add(
        Calendar(
            user_id=user.id,
            external_calendar_id=f"local-{user.id}",
            provider=CalendarProvider.google,
            name="Test Calendar",
            is_primary=True,
            sync_enabled=False,
        )
    )
    db_session.add(SchedulingPreferences(user_id=user.id))
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def auth_headers(test_user: User) -> dict[str, str]:
    token = sign_access_token(str(test_user.id), test_user.email)
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def auth_client(client: AsyncClient, auth_headers: dict[str, str]) -> AsyncClient:
    client.headers.update(auth_headers)
    return client


@pytest_asyncio.fixture
async def sample_event(db_session: AsyncSession, test_user: User) -> Event:
    cal = (
        await db_session.execute(
            select(Calendar).where(Calendar.user_id == test_user.id).limit(1)
        )
    ).scalar_one()
    start = datetime.now(timezone.utc) + timedelta(days=1)
    event = Event(
        calendar_id=cal.id,
        title="Pytest Event",
        start_time=start,
        end_time=start + timedelta(hours=1),
    )
    db_session.add(event)
    await db_session.commit()
    await db_session.refresh(event)
    return event
