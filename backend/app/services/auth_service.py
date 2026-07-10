import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError
from app.core.security import encrypt_secret, hash_password, verify_password
from app.db.models import Calendar, CalendarProvider, SchedulingPreferences, User
from app.services.email_verification import (
    assert_email_verified,
    mark_email_verified,
    send_verification_email,
)
from app.services.google_oauth import GOOGLE_SCOPES, exchange_google_code
from app.services.microsoft_oauth import exchange_microsoft_code


async def _ensure_preferences(db: AsyncSession, user: User) -> None:
    result = await db.execute(
        select(SchedulingPreferences).where(SchedulingPreferences.user_id == user.id)
    )
    if not result.scalar_one_or_none():
        db.add(SchedulingPreferences(user_id=user.id))


async def _get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(
        select(User)
        .options(selectinload(User.scheduling_preferences))
        .where(User.email == email.lower())
    )
    return result.scalar_one_or_none()


async def register_with_email(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    name: str | None = None,
    timezone: str = "UTC",
) -> User:
    normalized = email.strip().lower()
    if "@" not in normalized or "." not in normalized.split("@")[-1]:
        raise AppError(400, "invalid_email", "Enter a valid email address")
    if len(password) < 8:
        raise AppError(400, "weak_password", "Password must be at least 8 characters")

    existing = await _get_user_by_email(db, normalized)
    if existing:
        raise AppError(409, "email_taken", "An account with this email already exists")

    user = User(
        email=normalized,
        password_hash=hash_password(password),
        name=(name or normalized.split("@")[0]).strip() or "User",
        timezone=timezone or "UTC",
    )
    db.add(user)
    await db.flush()
    db.add(
        Calendar(
            user_id=user.id,
            external_calendar_id=f"local-{user.id}",
            provider=CalendarProvider.google,
            name="Local Calendar",
            is_primary=True,
            sync_enabled=False,
        )
    )
    await _ensure_preferences(db, user)
    await db.commit()
    await db.refresh(user)
    return user


async def login_with_email(db: AsyncSession, *, email: str, password: str) -> User:
    user = await _get_user_by_email(db, email.strip().lower())
    if not user or not user.password_hash:
        raise AppError(401, "invalid_credentials", "Invalid email or password")
    if not verify_password(password, user.password_hash):
        raise AppError(401, "invalid_credentials", "Invalid email or password")
    assert_email_verified(user)
    return user


async def ensure_dev_user(db: AsyncSession) -> User:
    user = await _get_user_by_email(db, "demo@meet.app")
    if not user:
        user = User(
            email="demo@meet.app",
            name="Demo User",
            timezone="America/New_York",
            work_hours_start="09:00",
            work_hours_end="17:00",
        )
        db.add(user)
        await db.flush()
        db.add(
            Calendar(
                user_id=user.id,
                external_calendar_id=f"local-{user.id}",
                provider=CalendarProvider.google,
                name="Local Calendar",
                is_primary=True,
                sync_enabled=False,
            )
        )
    if not user.email_verified_at:
        await mark_email_verified(db, user)
    await _ensure_preferences(db, user)
    await db.commit()
    await db.refresh(user)
    return user


def _google_profile(tokens: dict[str, Any]) -> dict[str, Any]:
    credentials = Credentials(
        token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        scopes=tokens.get("scopes") or GOOGLE_SCOPES,
    )
    service = build("oauth2", "v2", credentials=credentials, cache_discovery=False)
    return service.userinfo().get().execute()


def _google_calendars(tokens: dict[str, Any]) -> list[dict[str, Any]]:
    credentials = Credentials(
        token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        scopes=tokens.get("scopes") or GOOGLE_SCOPES,
    )
    service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
    response = service.calendarList().list(minAccessRole="reader").execute()
    return response.get("items", [])


async def upsert_user_from_google(
    db: AsyncSession, code: str, code_verifier: str | None = None
) -> User:
    tokens = await asyncio.to_thread(exchange_google_code, code, code_verifier)
    profile = await asyncio.to_thread(_google_profile, tokens)
    calendars = await asyncio.to_thread(_google_calendars, tokens)

    email = (profile.get("email") or "").lower()
    user = await _get_user_by_email(db, email)
    if not user:
        user = User(email=email)
        db.add(user)
        await db.flush()

    user.name = profile.get("name") or user.name
    user.google_id = profile.get("id") or user.google_id
    user.avatar_url = profile.get("picture") or user.avatar_url
    if not user.email_verified_at:
        await mark_email_verified(db, user)
    await _ensure_preferences(db, user)

    encrypted_access = encrypt_secret(tokens["access_token"])
    encrypted_refresh = encrypt_secret(tokens["refresh_token"]) if tokens.get("refresh_token") else None
    token_expiry = tokens.get("token_expiry")

    primary_seen = False
    for item in calendars or [{"id": "primary", "summary": "Google Calendar", "primary": True}]:
        external_id = item.get("id") or "primary"
        result = await db.execute(
            select(Calendar).where(
                Calendar.provider == CalendarProvider.google,
                Calendar.external_calendar_id == external_id,
            )
        )
        calendar = result.scalar_one_or_none()
        if not calendar:
            calendar = Calendar(
                user_id=user.id,
                provider=CalendarProvider.google,
                external_calendar_id=external_id,
            )
            db.add(calendar)
        calendar.user_id = user.id
        calendar.name = item.get("summary") or "Google Calendar"
        calendar.is_primary = bool(item.get("primary")) or not primary_seen
        calendar.sync_enabled = True
        calendar.access_token = encrypted_access
        if encrypted_refresh:
            calendar.refresh_token = encrypted_refresh
        calendar.token_expiry = token_expiry
        primary_seen = primary_seen or calendar.is_primary

    await db.commit()
    await db.refresh(user)
    return user


async def _microsoft_profile(access_token: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            "https://graph.microsoft.com/v1.0/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        response.raise_for_status()
        return response.json()


async def _microsoft_calendars(access_token: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            "https://graph.microsoft.com/v1.0/me/calendars",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        response.raise_for_status()
        return response.json().get("value", [])


async def upsert_user_from_microsoft(db: AsyncSession, code: str) -> User:
    tokens = await asyncio.to_thread(exchange_microsoft_code, code)
    profile = await _microsoft_profile(tokens["access_token"])
    calendars = await _microsoft_calendars(tokens["access_token"])

    email = (
        profile.get("mail")
        or profile.get("userPrincipalName")
        or profile.get("id")
        or ""
    ).lower()
    user = await _get_user_by_email(db, email)
    if not user:
        user = User(email=email)
        db.add(user)
        await db.flush()

    user.name = profile.get("displayName") or user.name
    if not user.email_verified_at:
        await mark_email_verified(db, user)
    await _ensure_preferences(db, user)

    encrypted_access = encrypt_secret(tokens["access_token"])
    encrypted_refresh = encrypt_secret(tokens["refresh_token"]) if tokens.get("refresh_token") else None
    token_expiry = datetime.now(timezone.utc) + timedelta(seconds=int(tokens.get("expires_in", 3600)))

    primary_seen = False
    for item in calendars or [{"id": "primary", "name": "Outlook Calendar", "isDefaultCalendar": True}]:
        external_id = item.get("id") or "primary"
        result = await db.execute(
            select(Calendar).where(
                Calendar.provider == CalendarProvider.outlook,
                Calendar.external_calendar_id == external_id,
            )
        )
        calendar = result.scalar_one_or_none()
        if not calendar:
            calendar = Calendar(
                user_id=user.id,
                provider=CalendarProvider.outlook,
                external_calendar_id=external_id,
            )
            db.add(calendar)
        calendar.user_id = user.id
        calendar.name = item.get("name") or "Outlook Calendar"
        calendar.is_primary = bool(item.get("isDefaultCalendar")) or not primary_seen
        calendar.sync_enabled = True
        calendar.access_token = encrypted_access
        if encrypted_refresh:
            calendar.refresh_token = encrypted_refresh
        calendar.token_expiry = token_expiry
        primary_seen = primary_seen or calendar.is_primary

    await db.commit()
    await db.refresh(user)
    return user
