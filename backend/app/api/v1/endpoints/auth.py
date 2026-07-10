from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.core.security import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    cookie_kwargs,
    sign_access_token,
    sign_refresh_token,
    verify_refresh_token,
)
from app.db.models import Calendar, CalendarProvider, SchedulingPreferences, User
from app.db.session import get_db
from app.services.auth_service import (
    ensure_dev_user,
    upsert_user_from_google,
    upsert_user_from_microsoft,
)
from app.services.google_oauth import get_google_auth_url
from app.services.microsoft_oauth import get_microsoft_auth_url
from app.services.serializers import (
    serialize_calendar,
    serialize_preferences,
    serialize_user,
)
from app.workers.sync import enqueue_calendar_sync

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(response: Response, user_id: str, email: str) -> str:
    access = sign_access_token(user_id, email)
    refresh = sign_refresh_token(user_id)
    opts = cookie_kwargs()
    response.set_cookie(ACCESS_COOKIE, access, max_age=15 * 60, **opts)
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=30 * 24 * 60 * 60, **opts)
    return access


@router.get("/status")
async def auth_status() -> dict:
    return {
        "googleConfigured": settings.google_configured(),
        "microsoftConfigured": settings.microsoft_configured(),
        "anthropicConfigured": settings.anthropic_configured(),
        "openaiConfigured": settings.openai_configured(),
        "elevenLabsConfigured": settings.elevenlabs_configured(),
        "slackConfigured": settings.slack_configured(),
        "devLoginEnabled": not settings.is_production,
    }


@router.get("/google")
async def google_login() -> RedirectResponse:
    if not settings.google_configured():
        raise AppError(
            503,
            "google_not_configured",
            "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env",
        )
    return RedirectResponse(get_google_auth_url("login"))


@router.get("/google/callback")
async def google_callback(
    code: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    if not code:
        raise AppError(400, "bad_request", "Missing OAuth code")
    user = await upsert_user_from_google(db, code)
    response = RedirectResponse(f"{settings.web_url}/calendar", status_code=302)
    _set_auth_cookies(response, str(user.id), user.email)
    result = await db.execute(
        select(Calendar).where(
            Calendar.user_id == user.id,
            Calendar.provider == CalendarProvider.google,
            Calendar.is_primary.is_(True),
        )
    )
    calendar = result.scalar_one_or_none()
    if calendar:
        await enqueue_calendar_sync(str(calendar.id))
    return response


@router.get("/microsoft")
async def microsoft_login() -> RedirectResponse:
    if not settings.microsoft_configured():
        raise AppError(
            503,
            "microsoft_not_configured",
            "Set MICROSOFT_CLIENT_ID and MICROSOFT_CLIENT_SECRET in .env",
        )
    return RedirectResponse(get_microsoft_auth_url("login"))


@router.get("/microsoft/callback")
async def microsoft_callback(
    code: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    if not code:
        raise AppError(400, "bad_request", "Missing OAuth code")
    user = await upsert_user_from_microsoft(db, code)
    response = RedirectResponse(f"{settings.web_url}/calendar", status_code=302)
    _set_auth_cookies(response, str(user.id), user.email)
    result = await db.execute(
        select(Calendar).where(
            Calendar.user_id == user.id,
            Calendar.provider == CalendarProvider.outlook,
            Calendar.is_primary.is_(True),
        )
    )
    calendar = result.scalar_one_or_none()
    if calendar:
        await enqueue_calendar_sync(str(calendar.id))
    return response


@router.post("/dev-login")
async def dev_login(response: Response, db: AsyncSession = Depends(get_db)):
    if settings.is_production:
        raise AppError(404, "not_found", "Not available")
    user = await ensure_dev_user(db)
    access = _set_auth_cookies(response, str(user.id), user.email)
    return {
        "user": {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "timezone": user.timezone,
        },
        "accessToken": access,
    }


@router.post("/refresh")
async def refresh_token(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AppError(401, "unauthorized", "No refresh token")
    try:
        payload = verify_refresh_token(token)
    except ValueError as exc:
        raise AppError(401, "unauthorized", str(exc)) from exc
    result = await db.execute(select(User).where(User.id == payload["sub"]))
    user = result.scalar_one_or_none()
    if not user:
        raise AppError(401, "unauthorized", "User not found")
    access = _set_auth_cookies(response, str(user.id), user.email)
    return {"ok": True, "accessToken": access}


@router.post("/logout")
async def logout(response: Response):
    opts = cookie_kwargs()
    response.delete_cookie(ACCESS_COOKIE, path=opts["path"])
    response.delete_cookie(REFRESH_COOKIE, path=opts["path"])
    return {"ok": True}


@router.get("/me")
async def me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cals = (
        await db.execute(select(Calendar).where(Calendar.user_id == user.id))
    ).scalars().all()
    prefs = (
        await db.execute(
            select(SchedulingPreferences).where(SchedulingPreferences.user_id == user.id)
        )
    ).scalar_one_or_none()
    return {
        "user": serialize_user(user),
        "calendars": [serialize_calendar(c) for c in cals],
        "preferences": serialize_preferences(prefs),
    }
