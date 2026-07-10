"""TOTP MFA helpers (optional second factor)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import struct
import time
from typing import Any

from app.core.security import decrypt_secret, encrypt_secret


def generate_totp_secret() -> str:
    return base64.b32encode(hashlib.sha256(str(time.time()).encode()).digest()[:20]).decode(
        "ascii"
    ).rstrip("=")


def _hotp(secret_b32: str, counter: int, digits: int = 6) -> str:
    pad = "=" * (-len(secret_b32) % 8)
    key = base64.b32decode(secret_b32.upper() + pad, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code % (10**digits)).zfill(digits)


def verify_totp(secret_b32: str, code: str, *, window: int = 1, step: int = 30) -> bool:
    if not code or not code.isdigit():
        return False
    counter = int(time.time()) // step
    for drift in range(-window, window + 1):
        if hmac.compare_digest(_hotp(secret_b32, counter + drift), code):
            return True
    return False


def provisioning_uri(secret: str, email: str, issuer: str = "Meet") -> str:
    return (
        f"otpauth://totp/{issuer}:{email}?secret={secret}&issuer={issuer}&algorithm=SHA1&digits=6&period=30"
    )


def store_mfa_secret(user_prefs: dict[str, Any] | None, secret: str) -> dict[str, Any]:
    prefs = dict(user_prefs or {})
    mfa = dict(prefs.get("mfa") or {})
    mfa["totpSecret"] = encrypt_secret(secret)
    mfa["enabled"] = False
    prefs["mfa"] = mfa
    return prefs


def enable_mfa(user_prefs: dict[str, Any] | None) -> dict[str, Any]:
    prefs = dict(user_prefs or {})
    mfa = dict(prefs.get("mfa") or {})
    mfa["enabled"] = True
    prefs["mfa"] = mfa
    return prefs


def mfa_secret_from_prefs(user_prefs: dict[str, Any] | None) -> str | None:
    mfa = (user_prefs or {}).get("mfa") or {}
    enc = mfa.get("totpSecret")
    if not enc:
        return None
    try:
        return decrypt_secret(enc)
    except Exception:  # noqa: BLE001
        return None


def mfa_enabled(user_prefs: dict[str, Any] | None) -> bool:
    return bool(((user_prefs or {}).get("mfa") or {}).get("enabled"))
