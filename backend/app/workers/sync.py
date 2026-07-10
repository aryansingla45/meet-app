from urllib.parse import urlparse

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from sqlalchemy import select

from app.core.config import settings
from app.db.models import Calendar, CalendarProvider
from app.db.session import SessionLocal
from app.services.google_sync import sync_google_calendar
from app.services.outlook_sync import sync_outlook_calendar

_pool: ArqRedis | None = None


def _redis_settings() -> RedisSettings:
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
        _pool = await create_pool(_redis_settings())
    return _pool


async def enqueue_calendar_sync(calendar_id: str) -> None:
    pool = await get_arq_pool()
    await pool.enqueue_job("sync_calendar", calendar_id)


async def sync_calendar(ctx: dict, calendar_id: str) -> dict[str, int]:
    async with SessionLocal() as db:
        result = await db.execute(select(Calendar).where(Calendar.id == calendar_id))
        calendar = result.scalar_one_or_none()
        if not calendar or not calendar.sync_enabled:
            return {"upserted": 0, "deleted": 0}
        if calendar.provider == CalendarProvider.google:
            return await sync_google_calendar(db, calendar.id)
        if calendar.provider == CalendarProvider.outlook:
            return await sync_outlook_calendar(db, calendar.id)
        return {"upserted": 0, "deleted": 0}


class WorkerSettings:
    functions = [sync_calendar]
    redis_settings = _redis_settings()
    max_jobs = 10
    job_timeout = 300
