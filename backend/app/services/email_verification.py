"""Email verification for password-based accounts."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError
from app.db.models import User
from app.services.email_service import send_email


def is_email_verified(user: User) -> bool:
    return user.email_verified_at is not None


def _new_token() -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(
        hours=settings.email_verification_ttl_hours
    )
    return token, expires


async def issue_verification_token(db: AsyncSession, user: User) -> str:
    token, expires = _new_token()
    user.email_verification_token = token
    user.email_verification_expires_at = expires
    await db.commit()
    await db.refresh(user)
    return token


async def mark_email_verified(db: AsyncSession, user: User) -> None:
    user.email_verified_at = datetime.now(timezone.utc)
    user.email_verification_token = None
    user.email_verification_expires_at = None
    await db.commit()


async def send_verification_email(db: AsyncSession, user: User) -> dict[str, Any]:
    token = await issue_verification_token(db, user)
    verify_url = (
        f"{settings.api_url.rstrip('/')}/api/v1/auth/verify-email?token={token}"
    )
    subject = "Verify your Meet account"
    text = (
        f"Hi {user.name or 'there'},\n\n"
        f"Confirm your email to use Meet:\n{verify_url}\n\n"
        f"This link expires in {settings.email_verification_ttl_hours} hours.\n\n"
        f"— Meet\n"
    )
    html = (
        f"<p>Hi {user.name or 'there'},</p>"
        f"<p>Confirm your email to use Meet:</p>"
        f'<p><a href="{verify_url}">Verify email</a></p>'
        f"<p>Or paste this link:<br><code>{verify_url}</code></p>"
        f"<p>This link expires in {settings.email_verification_ttl_hours} hours.</p>"
        f"<p>— Meet</p>"
    )
    result = await send_email(
        db,
        user=user,
        to=[user.email],
        subject=subject,
        text_body=text,
        html_body=html,
    )
    return {**result, "verifyUrl": verify_url if not settings.is_production else None}


async def verify_email_token(db: AsyncSession, token: str) -> User:
    if not token or len(token) < 16:
        raise AppError(400, "invalid_token", "Invalid verification link")
    from sqlalchemy import select

    result = await db.execute(
        select(User).where(User.email_verification_token == token.strip())
    )
    user = result.scalar_one_or_none()
    if not user:
        raise AppError(400, "invalid_token", "Verification link is invalid or already used")
    if user.email_verified_at:
        return user
    expires = user.email_verification_expires_at
    if expires and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires and expires < datetime.now(timezone.utc):
        raise AppError(400, "token_expired", "Verification link expired — request a new one")
    await mark_email_verified(db, user)
    await db.refresh(user)
    return user


def assert_email_verified(user: User) -> None:
    if not settings.email_verification_required():
        return
    if user.password_hash and not is_email_verified(user):
        raise AppError(
            403,
            "email_not_verified",
            "Verify your email before signing in. Check your inbox or resend verification.",
        )
