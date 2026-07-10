import hashlib
import hmac
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_db
from app.services.auth_service import ensure_dev_user
from app.services.conversation_router import route_message

router = APIRouter(prefix="/slack", tags=["slack"])


def _verify_slack(request: Request, body: bytes) -> None:
    if settings.node_env != "production" and not settings.slack_configured():
        return
    if not settings.slack_configured():
        raise AppError(503, "slack_not_configured", "Slack is not configured")
    timestamp = request.headers.get("X-Slack-Request-Timestamp", "")
    signature = request.headers.get("X-Slack-Signature", "")
    if abs(time.time() - int(timestamp or 0)) > 60 * 5:
        raise AppError(401, "slack_auth", "Stale Slack request")
    basestring = f"v0:{timestamp}:{body.decode('utf-8')}"
    digest = (
        "v0="
        + hmac.new(
            settings.slack_signing_secret.encode(),
            basestring.encode(),
            hashlib.sha256,
        ).hexdigest()
    )
    if not hmac.compare_digest(digest, signature):
        raise AppError(401, "slack_auth", "Invalid Slack signature")


@router.get("/status")
async def slack_status():
    return {"configured": settings.slack_configured()}


def _slack_text(result: dict) -> str:
    action = result.get("action")
    if action == "schedule":
        lines = [result.get("message") or "Schedule"]
        for i, p in enumerate((result.get("proposals") or [])[:3], 1):
            lines.append(f"{i}. `{p.get('startTime')}` → `{p.get('endTime')}`")
        return "\n".join(lines)
    if action == "ask_notes":
        return result.get("answer") or result.get("message") or "No answer"
    return result.get("message") or "OK"


async def _handle_command(db: AsyncSession, user: User, command: str, text: str) -> dict:
    cmd = command.lstrip("/").lower()
    # Map slash commands into unified router text
    if cmd in ("schedule", "meet"):
        prompt = text or "schedule a meeting"
    elif cmd in ("my-schedule", "schedule-today"):
        prompt = "what's on today"
    elif cmd in ("focus-mode", "focus"):
        prompt = text.strip() or "focus time"
    elif cmd in ("check-availability", "availability", "free"):
        prompt = text.strip() or "availability today"
    elif cmd in ("ask", "notes"):
        prompt = f"ask {text}" if text else "ask what were the key decisions"
    else:
        return {
            "response_type": "ephemeral",
            "text": (
                "Commands: `/schedule`, `/my-schedule`, `/focus-mode`, "
                "`/check-availability`, `/ask`"
            ),
        }

    result = await route_message(db, user, prompt, channel="slack")
    return {"response_type": "ephemeral", "text": _slack_text(result)}


@router.post("/commands")
async def slack_commands(request: Request, db: AsyncSession = Depends(get_db)):
    body = await request.body()
    _verify_slack(request, body)
    form = dict(await request.form())
    command = str(form.get("command") or "")
    text = str(form.get("text") or "")
    # Prefer mapped Slack user later; for now use demo user in non-prod
    user = await ensure_dev_user(db)
    return await _handle_command(db, user, command, text)


@router.post("/dev-command")
async def slack_dev_command(
    command: str = Form("schedule"),
    text: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    if settings.is_production:
        raise AppError(404, "not_found", "Not available")
    user = await ensure_dev_user(db)
    return await _handle_command(db, user, command, text)


class RouteBody(BaseModel):
    text: str
    channel: str = "api"


@router.post("/route")
async def slack_route_alias(
    body: RouteBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Dev helper — same as POST /conversation/route."""
    return await route_message(db, user, body.text, channel=body.channel)
