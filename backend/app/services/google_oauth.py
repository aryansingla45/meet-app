from typing import Any

from google_auth_oauthlib.flow import Flow

from app.core.config import settings
from app.core.errors import AppError
from app.services.oauth_state import create_oauth_state

GOOGLE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/gmail.send",
]


def _client_config() -> dict[str, Any]:
    if not settings.google_configured():
        raise AppError(500, "google_not_configured", "Google OAuth is not configured")
    return {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        }
    }


def _flow() -> Flow:
    return Flow.from_client_config(
        _client_config(),
        scopes=GOOGLE_SCOPES,
        redirect_uri=settings.google_redirect_uri,
    )


async def get_google_auth_url(
    intent: str = "login",
    user_id: str | None = None,
) -> str:
    oauth = await create_oauth_state(provider="google", intent=intent, user_id=user_id)
    flow = _flow()
    flow.code_verifier = oauth["code_verifier"]
    kwargs: dict[str, Any] = {
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": oauth["state"],
    }
    # PKCE when supported by installed google-auth-oauthlib
    try:
        authorization_url, _state = flow.authorization_url(
            **kwargs,
            code_challenge=oauth["code_challenge"],
            code_challenge_method="S256",
        )
    except TypeError:
        authorization_url, _state = flow.authorization_url(**kwargs)
    return authorization_url


def exchange_google_code(code: str, code_verifier: str | None = None) -> dict[str, Any]:
    flow = _flow()
    if code_verifier:
        flow.code_verifier = code_verifier
    flow.fetch_token(code=code)
    credentials = flow.credentials
    return {
        "access_token": credentials.token,
        "refresh_token": credentials.refresh_token,
        "token_expiry": credentials.expiry,
        "scopes": list(credentials.scopes or GOOGLE_SCOPES),
        "id_token": credentials.id_token,
    }
