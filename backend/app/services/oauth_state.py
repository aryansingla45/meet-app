"""OAuth state + PKCE helpers (Redis-backed)."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from typing import Any

from app.services.redis_client import get_redis

TTL_SECONDS = 600


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_pkce() -> tuple[str, str]:
    verifier = _b64url(secrets.token_bytes(32))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


async def create_oauth_state(
    *,
    provider: str,
    intent: str = "login",
    user_id: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, str]:
    state = secrets.token_urlsafe(24)
    verifier, challenge = generate_pkce()
    payload = {
        "provider": provider,
        "intent": intent,
        "userId": user_id,
        "verifier": verifier,
        **(extra or {}),
    }
    try:
        redis = await get_redis()
        await redis.setex(f"oauth:{state}", TTL_SECONDS, json.dumps(payload))
    except Exception:  # noqa: BLE001 — fall back to unsigned state payload
        # Encode minimal state for local/dev without Redis
        state = _b64url(json.dumps({**payload, "dev": True}).encode())
    return {"state": state, "code_verifier": verifier, "code_challenge": challenge}


async def consume_oauth_state(state: str | None) -> dict[str, Any] | None:
    if not state:
        return None
    try:
        redis = await get_redis()
        raw = await redis.get(f"oauth:{state}")
        if raw:
            await redis.delete(f"oauth:{state}")
            return json.loads(raw)
    except Exception:  # noqa: BLE001
        pass
    # Dev fallback: base64 JSON state
    try:
        pad = "=" * (-len(state) % 4)
        data = json.loads(base64.urlsafe_b64decode(state + pad).decode("utf-8"))
        if isinstance(data, dict) and data.get("dev"):
            return data
    except Exception:  # noqa: BLE001
        return {"intent": state, "provider": "unknown"}
    return None
