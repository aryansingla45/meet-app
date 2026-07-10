"""Redis sliding-window rate limiter."""

from __future__ import annotations

import time

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.services.redis_client import get_redis


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limit mutating API calls per client IP (and user cookie when present)."""

    async def dispatch(self, request: Request, call_next):
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            return await call_next(request)
        path = request.url.path
        if not path.startswith("/api/v1"):
            return await call_next(request)
        if path.startswith("/api/v1/health") or path.startswith("/api/v1/metrics"):
            return await call_next(request)
        if "/webhooks/" in path:
            return await call_next(request)

        limit = settings.rate_limit_per_minute
        if limit <= 0:
            return await call_next(request)

        client = request.client.host if request.client else "unknown"
        user_hint = request.cookies.get("meet_access", "")[:16]
        key = f"rl:{client}:{user_hint}:{path.split('/')[3] if len(path.split('/')) > 3 else 'api'}"
        window = int(time.time() // 60)

        try:
            redis = await get_redis()
            bucket = f"{key}:{window}"
            count = await redis.incr(bucket)
            if count == 1:
                await redis.expire(bucket, 120)
            if count > limit:
                return JSONResponse(
                    status_code=429,
                    content={
                        "code": "rate_limited",
                        "message": f"Too many requests. Limit {limit}/min.",
                    },
                    headers={"Retry-After": "60"},
                )
        except Exception:  # noqa: BLE001 — never block API if Redis is down
            pass

        return await call_next(request)
