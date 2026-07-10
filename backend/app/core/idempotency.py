"""Idempotency-Key middleware for mutating authenticated routes."""

from __future__ import annotations

import json
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.security import ACCESS_COOKIE, verify_access_token
from app.db.models import IdempotencyKey
from app.db.session import SessionLocal


IDEMPOTENT_PREFIXES = (
    "/api/v1/scheduling/",
    "/api/v1/events",
    "/api/v1/bots/sessions",
    "/api/v1/notes",
    "/api/v1/voice/parse",
)


class IdempotencyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method not in {"POST", "PUT", "PATCH"}:
            return await call_next(request)
        path = request.url.path
        if not any(path.startswith(p) for p in IDEMPOTENT_PREFIXES):
            return await call_next(request)

        key = request.headers.get("Idempotency-Key") or request.headers.get("idempotency-key")
        if not key:
            return await call_next(request)

        user_id = await _user_id_from_request(request)
        if not user_id:
            return await call_next(request)

        async with SessionLocal() as db:
            existing = (
                await db.execute(
                    select(IdempotencyKey).where(
                        IdempotencyKey.user_id == user_id,
                        IdempotencyKey.key == key,
                    )
                )
            ).scalar_one_or_none()
            if existing:
                return JSONResponse(
                    status_code=existing.status_code,
                    content=existing.response_json,
                    headers={"X-Idempotent-Replay": "true"},
                )

        response = await call_next(request)
        if response.status_code >= 500:
            return response

        body = b""
        if hasattr(response, "body_iterator"):
            chunks: list[bytes] = []
            async for chunk in response.body_iterator:
                chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode())
            body = b"".join(chunks)
        elif hasattr(response, "body"):
            body = response.body

        try:
            payload: Any = json.loads(body.decode("utf-8") or "{}")
        except Exception:  # noqa: BLE001
            payload = {"raw": body.decode("utf-8", errors="replace")[:2000]}

        async with SessionLocal() as db:
            db.add(
                IdempotencyKey(
                    user_id=user_id,
                    key=key,
                    method=request.method,
                    path=path,
                    status_code=response.status_code,
                    response_json=payload if isinstance(payload, dict) else {"data": payload},
                )
            )
            try:
                await db.commit()
            except Exception:  # noqa: BLE001 — race: another request stored first
                await db.rollback()

        return Response(
            content=body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
        )


async def _user_id_from_request(request: Request) -> str | None:
    token = None
    auth = request.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    if not token:
        token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        return None
    try:
        payload = verify_access_token(token)
        return str(payload.get("sub"))
    except ValueError:
        return None
