"""Unified conversation router — Slack / voice / email text → same NLU actions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.services.conflicts import find_conflicts_for_user
from app.services.events import create_event
from app.services.nlu import parse_scheduling_request
from app.services.propose import propose_times
from app.services.rag import ask
from app.services.serializers import serialize_event


async def route_message(
    db: AsyncSession,
    user: User,
    text: str,
    *,
    channel: str = "api",
) -> dict[str, Any]:
    """
    Route free-text into schedule / focus / availability / notes-ask intents.
    """
    raw = (text or "").strip()
    lower = raw.lower()

    if not raw:
        return {
            "action": "help",
            "channel": channel,
            "message": "Try: schedule a meeting, focus time, what's on today, or ask about notes.",
        }

    # Explicit notes / RAG
    if lower.startswith(("ask ", "what did", "what were", "summarize", "notes:")):
        question = raw.split(":", 1)[-1].strip() if raw.lower().startswith("notes:") else raw
        result = await ask(db, user.id, question)
        return {
            "action": "ask_notes",
            "channel": channel,
            "question": question,
            "answer": result.get("answer"),
            "sources": result.get("sources", []),
            "message": result.get("answer"),
        }

    if any(k in lower for k in ("focus", "deep work", "heads down")):
        start = datetime.now(timezone.utc) + timedelta(minutes=5)
        end = start + timedelta(hours=1)
        created = await create_event(
            db,
            user.id,
            {
                "title": "Focus Block" if "focus" in lower else raw[:80],
                "startTime": start,
                "endTime": end,
                "isFocusBlock": True,
                "createdByAi": True,
            },
        )
        return {
            "action": "focus",
            "channel": channel,
            "event": created.get("event"),
            "message": f"Focus block created at {created.get('event', {}).get('startTime')}",
        }

    if any(k in lower for k in ("what's on", "what is on", "my schedule", "today", "availability")):
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        events = await find_conflicts_for_user(db, user.id, start, end)
        return {
            "action": "availability",
            "channel": channel,
            "events": [serialize_event(e) for e in events],
            "message": (
                "No events today."
                if not events
                else "Today: " + ", ".join(f"{e.title} @ {e.start_time.strftime('%H:%M')}" for e in events[:8])
            ),
        }

    # Default: scheduling NLU
    intent = await parse_scheduling_request(raw, user.timezone)
    proposals = await propose_times(
        db, user.id, duration_minutes=intent.get("durationMinutes") or 30
    )
    conflicts = []
    if intent.get("startTime") and intent.get("endTime"):
        conflicts = await find_conflicts_for_user(
            db,
            user.id,
            datetime.fromisoformat(intent["startTime"].replace("Z", "+00:00")),
            datetime.fromisoformat(intent["endTime"].replace("Z", "+00:00")),
        )

    return {
        "action": "schedule",
        "channel": channel,
        "intent": intent,
        "proposals": proposals,
        "conflicts": [serialize_event(c) for c in conflicts],
        "message": (
            f"Parsed “{intent.get('title') or 'Meeting'}”. "
            f"{len(proposals)} open slot(s)."
            + (f" {len(conflicts)} conflict(s)." if conflicts else "")
        ),
    }
