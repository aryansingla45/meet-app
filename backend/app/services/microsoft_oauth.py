from typing import Any

import msal

from app.core.config import settings
from app.core.errors import AppError
from app.services.oauth_state import create_oauth_state

MICROSOFT_SCOPES = [
    "User.Read",
    "Calendars.ReadWrite",
    "offline_access",
]


def _authority() -> str:
    return f"https://login.microsoftonline.com/{settings.microsoft_tenant or 'common'}"


def _client() -> msal.ConfidentialClientApplication:
    if not settings.microsoft_configured():
        raise AppError(500, "microsoft_not_configured", "Microsoft OAuth is not configured")
    return msal.ConfidentialClientApplication(
        settings.microsoft_client_id,
        authority=_authority(),
        client_credential=settings.microsoft_client_secret,
    )


async def get_microsoft_auth_url(
    intent: str = "login",
    user_id: str | None = None,
) -> str:
    oauth = await create_oauth_state(provider="microsoft", intent=intent, user_id=user_id)
    return _client().get_authorization_request_url(
        scopes=MICROSOFT_SCOPES,
        state=oauth["state"],
        redirect_uri=settings.microsoft_redirect_uri,
        prompt="select_account",
    )


def exchange_microsoft_code(code: str) -> dict[str, Any]:
    result: dict[str, Any] = _client().acquire_token_by_authorization_code(
        code,
        scopes=MICROSOFT_SCOPES,
        redirect_uri=settings.microsoft_redirect_uri,
    )
    if "access_token" not in result:
        raise AppError(
            400,
            "microsoft_oauth_failed",
            result.get("error_description") or "Microsoft OAuth token exchange failed",
            result,
        )
    return result


def refresh_microsoft_token(refresh_token: str) -> dict[str, Any]:
    result: dict[str, Any] = _client().acquire_token_by_refresh_token(
        refresh_token,
        scopes=MICROSOFT_SCOPES,
    )
    if "access_token" not in result:
        raise AppError(
            401,
            "microsoft_refresh_failed",
            result.get("error_description") or "Microsoft token refresh failed",
            result,
        )
    return result
