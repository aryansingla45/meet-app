"""Shared arq queue helpers (calendar sync + meeting bots)."""

from __future__ import annotations

from urllib.parse import urlparse

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import settings

_pool: ArqRedis | None = None


def redis_settings() -> RedisSettings:
    parsed = urlparse(settings.redis_url)
    return RedisSettings(
        host=parsed.hostname or "localhost",
        port=parsed.port or 6379,
        database=int((parsed.path or "/0").strip("/") or 0),
        password=parsed.password,
        username=parsed.username,
        ssl=parsed.scheme == "rediss",
    )


async def get_arq_pool() -> ArqRedis:
    global _pool
    if _pool is None:
        _pool = await create_pool(redis_settings())
    return _pool


async def enqueue_calendar_sync(calendar_id: str) -> None:
    pool = await get_arq_pool()
    await pool.enqueue_job("sync_calendar", calendar_id)


async def enqueue_bot_join(session_id: str) -> None:
    pool = await get_arq_pool()
    await pool.enqueue_job("run_bot_session", session_id)
