# Meet FastAPI backend

## Setup

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -e ".[dev]"
```

Uses the **repo root** `.env` (`DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, OAuth, bots, Gmail, …).

Schema bootstrap (empty DB or column patches):

```bash
python scripts/ensure_schema.py
python scripts/seed.py
```

## Run API

```bash
uvicorn app.main:app --reload --port 3001
# or from repo root: pnpm dev:api
```

- Docs: http://localhost:3001/docs  
- Health: http://localhost:3001/api/v1/health  
- Metrics: http://localhost:3001/api/v1/metrics  

Middleware: CORS, **rate limit** (Redis), **Idempotency-Key** on mutating routes.

## Workers

```bash
# All-in-one (sync + bots + webhook renew + weekly digest)
arq app.workers.sync.WorkerSettings

# Split (scale-out)
arq app.workers.sync_worker.WorkerSettings
arq app.workers.bots_worker.WorkerSettings
arq app.workers.notifications_worker.WorkerSettings
```

Set `RUN_WORKERS=false` on API replicas when workers run separately.

## Main route groups (`/api/v1`)

| Prefix | Purpose |
|--------|---------|
| `/auth` | Register/login, OAuth, refresh, me |
| `/calendars` | Connect, sync, watch, Google/Outlook webhooks, email-status |
| `/events` | CRUD + conflicts |
| `/scheduling` | Parse, propose, confirm, availability, **freebusy** |
| `/bots` | Fleet, sessions, Recall webhook, session ask |
| `/notes` | CRUD, ask/search, import, stats, reindex |
| `/voice` | Transcribe, speak, parse; **WS** `/voice/stream` |
| `/conversation` | Unified text router (schedule / focus / notes) |
| `/slack` | Slash commands |
| `/users` | Profile, scheduling prefs, notification prefs, MFA, GDPR export/delete |
| `/notifications` | List/read + SSE stream |
| `/analytics` | Weekly insights, digest preview/send, audit |

## Notable services

- `services/propose.py` — slots with lunch, DND, travel buffer, max meetings/day  
- `services/conflicts.py` + `recurrence.py` — overlap + RRULE expand  
- `services/bot_joiner.py` / `recall_client.py` — simulated + Recall live join  
- `services/rag.py` — embeddings, pgvector search, ask  
- `services/email_service.py` — Gmail API / app password post-meeting mail  
- `services/conversation_router.py` — shared NLU routing  

## Tests

```bash
pytest
```

## Optional deps

- **S3 recordings:** `pip install boto3` + `BOT_STORAGE_S3_BUCKET`  
- **pgvector:** Docker image `pgvector/pgvector:pg15` (Compose default)
