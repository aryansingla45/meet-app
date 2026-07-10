"""Bot-only worker process: arq app.workers.bots_worker.WorkerSettings"""

from app.services.bot_joiner import run_bot_session
from app.workers.queue import redis_settings


class WorkerSettings:
    functions = [run_bot_session]
    redis_settings = redis_settings()
    max_jobs = 5
    job_timeout = 3600
