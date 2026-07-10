from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.redis_client import get_redis

router = APIRouter(tags=["health"])

_started = datetime.now(timezone.utc)
_request_count = 0


def bump_request_count() -> None:
    global _request_count
    _request_count += 1


@router.get("/")
async def api_index() -> dict:
    return {
        "name": "meet-api",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/api/v1/health",
    }


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "meet-api"}


@router.get("/health/ready")
async def ready(
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> dict:
    db_ok = False
    redis_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    try:
        redis_ok = bool(await redis.ping())
    except Exception:
        redis_ok = False
    status = "ok" if db_ok and redis_ok else "degraded"
    return {"status": status, "database": db_ok, "redis": redis_ok}


@router.get("/metrics")
async def metrics() -> PlainTextResponse:
    uptime = (datetime.now(timezone.utc) - _started).total_seconds()
    body = (
        "# HELP meet_up 1 if process is up\n"
        "# TYPE meet_up gauge\n"
        "meet_up 1\n"
        "# HELP meet_process_uptime_seconds Process uptime\n"
        "# TYPE meet_process_uptime_seconds gauge\n"
        f"meet_process_uptime_seconds {uptime:.3f}\n"
        "# HELP meet_http_requests_total Request count\n"
        "# TYPE meet_http_requests_total counter\n"
        f"meet_http_requests_total {_request_count}\n"
    )
    return PlainTextResponse(content=body, media_type="text/plain; version=0.0.4")
