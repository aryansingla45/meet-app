"""Notifications / digest worker: arq app.workers.notifications_worker.WorkerSettings"""

from arq import cron

from app.workers.queue import redis_settings
from app.workers.sync import renew_webhooks, send_weekly_digests


class WorkerSettings:
    functions = [renew_webhooks, send_weekly_digests]
    cron_jobs = [
        cron(renew_webhooks, hour={0, 6, 12, 18}, minute=15),
        cron(send_weekly_digests, weekday={0}, hour=9, minute=0),
    ]
    redis_settings = redis_settings()
    max_jobs = 5
    job_timeout = 600
