import base64
import hashlib
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from jose import JWTError, jwt

from app.core.config import settings

ACCESS_COOKIE = "meet_access"
REFRESH_COOKIE = "meet_refresh"
ACCESS_TTL_MINUTES = 15
REFRESH_TTL_DAYS = 30
ALGORITHM = "HS256"


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def _key_bytes() -> bytes:
    return hashlib.sha256(settings.token_encryption_key.encode("utf-8")).digest()


def encrypt_secret(plain: str) -> str:
    iv = os.urandom(12)
    aesgcm = AESGCM(_key_bytes())
    encrypted = aesgcm.encrypt(iv, plain.encode("utf-8"), None)
    # cryptography appends 16-byte tag at end
    ciphertext, tag = encrypted[:-16], encrypted[-16:]
    return f"{_b64url_encode(iv)}.{_b64url_encode(tag)}.{_b64url_encode(ciphertext)}"


def decrypt_secret(payload: str) -> str:
    iv_b64, tag_b64, data_b64 = payload.split(".")
    iv = _b64url_decode(iv_b64)
    tag = _b64url_decode(tag_b64)
    data = _b64url_decode(data_b64)
    aesgcm = AESGCM(_key_bytes())
    plain = aesgcm.decrypt(iv, data + tag, None)
    return plain.decode("utf-8")


def hash_password(password: str) -> str:
    import bcrypt

    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    import bcrypt

    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def sign_access_token(user_id: str, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TTL_MINUTES),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def sign_refresh_token(user_id: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(days=REFRESH_TTL_DAYS),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def verify_access_token(token: str) -> dict[str, Any]:
    try:
        decoded = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise ValueError("Invalid access token") from exc
    if decoded.get("type") != "access":
        raise ValueError("Invalid token type")
    return decoded


def verify_refresh_token(token: str) -> dict[str, Any]:
    try:
        decoded = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise ValueError("Invalid refresh token") from exc
    if decoded.get("type") != "refresh":
        raise ValueError("Invalid token type")
    return decoded


def cookie_kwargs() -> dict[str, Any]:
    return {
        "httponly": True,
        "secure": settings.is_production,
        "samesite": "lax",
        "path": "/",
    }
