"""Worker entrypoints split by domain (still one arq process by default).

Run:
  arq app.workers.sync.WorkerSettings          # all jobs (default)
  arq app.workers.bots_worker.WorkerSettings   # bots only
  arq app.workers.notifications_worker.WorkerSettings
"""

from __future__ import annotations

from arq import cron
from sqlalchemy import select

from app.db.models import Calendar, CalendarProvider, User
from app.db.session import SessionLocal
from app.services.bot_joiner import run_bot_session
from app.services.calendar_webhooks import renew_expiring_webhooks
from app.services.google_sync import sync_google_calendar
from app.services.outlook_sync import sync_outlook_calendar
from app.workers.queue import enqueue_bot_join, enqueue_calendar_sync, redis_settings

__all__ = [
    "enqueue_bot_join",
    "enqueue_calendar_sync",
    "renew_webhooks",
    "run_bot_session",
    "send_weekly_digests",
    "sync_calendar",
    "WorkerSettings",
]


async def sync_calendar(ctx: dict, calendar_id: str) -> dict[str, int]:
    async with SessionLocal() as db:
        result = await db.execute(select(Calendar).where(Calendar.id == calendar_id))
        calendar = result.scalar_one_or_none()
        if not calendar or not calendar.sync_enabled:
            return {"upserted": 0, "deleted": 0}
        if calendar.provider == CalendarProvider.google:
            return await sync_google_calendar(db, calendar.id)
        if calendar.provider == CalendarProvider.outlook:
            return await sync_outlook_calendar(db, calendar.id)
        return {"upserted": 0, "deleted": 0}


async def renew_webhooks(ctx: dict) -> dict:
    async with SessionLocal() as db:
        return await renew_expiring_webhooks(db)


async def send_weekly_digests(ctx: dict) -> dict:
    """Email weekly digests to users who opted in."""
    from app.api.v1.endpoints.analytics import _summarize, _week_bounds
    from app.db.models import Event
    from app.services.email_service import send_email
    from datetime import datetime, timedelta

    sent = 0
    skipped = 0
    async with SessionLocal() as db:
        users = (await db.execute(select(User))).scalars().all()
        for user in users:
            prefs = (user.preferences_json or {}).get("notifications") or {}
            if not prefs.get("weeklyDigest"):
                skipped += 1
                continue
            if prefs.get("email") is False:
                skipped += 1
                continue
            from_, to = _week_bounds(datetime.utcnow())
            events = (
                await db.execute(
                    select(Event)
                    .join(Calendar, Event.calendar_id == Calendar.id)
                    .where(
                        Calendar.user_id == user.id,
                        Event.start_time >= from_,
                        Event.start_time <= to,
                    )
                )
            ).scalars().all()
            stats = _summarize(list(events))
            text = (
                f"Hi {user.name or 'there'},\n\n"
                f"This week: {stats['meetingHours']}h meetings, "
                f"{stats['focusHours']}h focus, {stats['eventCount']} events.\n\n"
                f"— Meet Assistant\n"
            )
            result = await send_email(
                db,
                user=user,
                to=[user.email],
                subject="Your Meet weekly digest",
                text_body=text,
            )
            if result.get("ok"):
                sent += 1
            else:
                skipped += 1
    return {"sent": sent, "skipped": skipped}


class WorkerSettings:
    """Default all-in-one worker — split via bots_worker / notifications_worker if needed."""

    functions = [sync_calendar, run_bot_session, renew_webhooks, send_weekly_digests]
    cron_jobs = [
        cron(renew_webhooks, hour={0, 6, 12, 18}, minute=15),
        cron(send_weekly_digests, weekday={0}, hour=9, minute=0),  # Monday 09:00
    ]
    redis_settings = redis_settings()
    max_jobs = 10
    job_timeout = 600
