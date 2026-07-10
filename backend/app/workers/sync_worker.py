"""Calendar sync-only worker: arq app.workers.sync_worker.WorkerSettings"""

from app.workers.queue import redis_settings
from app.workers.sync import sync_calendar


class WorkerSettings:
    functions = [sync_calendar]
    redis_settings = redis_settings()
    max_jobs = 10
    job_timeout = 600
