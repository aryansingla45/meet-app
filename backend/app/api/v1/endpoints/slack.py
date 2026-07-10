import hashlib
import hmac
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError
from app.db.models import Calendar, Event, User
from app.db.session import get_db
from app.services.auth_service import ensure_dev_user
from app.services.events import create_event
from app.services.nlu import parse_scheduling_request
from app.services.propose import propose_times
from app.services.serializers import serialize_event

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


async def _handle_command(db: AsyncSession, user: User, command: str, text: str) -> dict:
    cmd = command.lstrip("/")
    if cmd in ("schedule", "meet"):
        intent = await parse_scheduling_request(text or "schedule a meeting", user.timezone)
        proposals = await propose_times(
            db, user.id, duration_minutes=intent.get("durationMinutes") or 30
        )
        lines = [f"Parsed: *{intent.get('title') or 'Meeting'}*"]
        for i, p in enumerate(proposals[:3], 1):
            lines.append(f"{i}. `{p.get('startTime')}` → `{p.get('endTime')}`")
        return {"response_type": "ephemeral", "text": "\n".join(lines)}

    if cmd in ("my-schedule", "schedule-today"):
        start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        result = await db.execute(
            select(Event)
            .join(Calendar, Event.calendar_id == Calendar.id)
            .where(
                Calendar.user_id == user.id,
                Event.start_time >= start,
                Event.start_time < end,
            )
            .order_by(Event.start_time.asc())
        )
        events = result.scalars().all()
        if not events:
            return {"response_type": "ephemeral", "text": "No events today."}
        lines = ["*Today:*"]
        for e in events:
            lines.append(f"• {e.start_time.strftime('%H:%M')} {e.title}")
        return {"response_type": "ephemeral", "text": "\n".join(lines)}

    if cmd in ("focus-mode", "focus"):
        start = datetime.utcnow() + timedelta(minutes=5)
        end = start + timedelta(hours=1)
        created = await create_event(
            db,
            user.id,
            {
                "title": text.strip() or "Focus Block",
                "startTime": start,
                "endTime": end,
                "isFocusBlock": True,
                "createdByAi": True,
            },
        )
        ev = created.get("event", {})
        return {
            "response_type": "ephemeral",
            "text": f"Focus block created: *{ev.get('title')}* at `{ev.get('startTime')}`",
        }

    return {
        "response_type": "ephemeral",
        "text": "Commands: `/schedule`, `/my-schedule`, `/focus-mode`",
    }


@router.post("/commands")
async def slack_commands(request: Request, db: AsyncSession = Depends(get_db)):
    body = await request.body()
    _verify_slack(request, body)
    form = dict(await request.form())
    command = str(form.get("command") or "")
    text = str(form.get("text") or "")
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
