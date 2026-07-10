# Meet — AI Calendar Assistant

AI-powered calendar assistant (scheduling, meeting bots, notes/RAG, voice).  
Status vs design: [`PRODUCT_STATUS.md`](PRODUCT_STATUS.md) · remaining work: [`TODO.md`](TODO.md)

## Stack

- **API:** Python FastAPI (`backend/`)
- **Workers:** arq (calendar sync, bots, webhooks renew, weekly digest)
- **Web:** React + Vite + TanStack Query/Router + Tailwind (`apps/web`)
- **Mobile:** Expo React Native (`apps/mobile`)
- **DB:** PostgreSQL 15 + **pgvector** + SQLAlchemy / Alembic
- **Cache / queue:** Redis (+ arq jobs; Kafka optional later)
- **Local infra:** Docker Compose (Postgres `:5433`, Redis `:6381`)

## Quick start

```bash
# Requires Python 3.12+, Node 20+, Docker, pnpm
pnpm setup
pnpm dev:api    # terminal 1 — FastAPI :3001
pnpm dev:web    # terminal 2 — React :5173
# optional
pnpm dev:worker # arq worker (or set RUN_WORKERS=true on API)
```

- Web: http://localhost:5173  
- API health: http://localhost:3001/api/v1/health  
- API docs: http://localhost:3001/docs  

Copy `.env.example` → `.env`. Use Meet Postgres:

`DATABASE_URL=postgresql://meet:meet@localhost:5433/meet_app`

## What’s built (product)

| Area | Notes |
|------|--------|
| Auth | Email/password signup+login, Google/Microsoft OAuth, MFA TOTP, GDPR export/delete |
| Calendar | Google + Outlook sync, push webhooks (needs public `API_URL`), free/busy |
| Scheduling | NL parse, conflicts (incl. RRULE), propose times (DND / travel / lunch / max-day) |
| Meeting bots | Manager + simulated/Recall joiner → transcript → notes/RAG → optional Gmail |
| Notes / RAG | Chunk + embed, pgvector (JSON fallback), ask with citations, import .md/.txt |
| Voice | Browser STT, Whisper upload/stream WS + VAD, TTS, schedule or ask-notes |
| **Live coach** | Deepgram multi-speaker STT + RAG overlay (`/coach`, `WS /coach/stream`) |
| Slack | `/schedule`, `/my-schedule`, `/focus-mode`, `/check-availability`, `/ask` |
| Other | In-app notifications (SSE), weekly digest, rate limits, idempotency keys |

## Workspace layout

```
backend/           # FastAPI + SQLAlchemy + arq workers
apps/web/          # React dashboard (/calendar, /bots, /notes, /voice, …)
apps/mobile/       # Expo MVP
libs/shared/       # Shared types
infrastructure/    # K8s / Terraform / monitoring blueprints
```

## Useful commands

| Command | Description |
|---------|-------------|
| `pnpm setup` | Install JS + Python deps, Docker, migrate/seed |
| `pnpm dev:api` | FastAPI with reload on `:3001` |
| `pnpm dev:web` | Vite web app |
| `pnpm dev:mobile` | Expo mobile |
| `pnpm dev:worker` | Default all-in-one arq worker |
| `pnpm db:migrate` | Alembic upgrade / schema ensure |
| `pnpm db:seed` | Seed demo user |
| `pnpm test` | Backend pytest |

### Split workers (optional)

```bash
arq app.workers.sync.WorkerSettings                 # all jobs
arq app.workers.sync_worker.WorkerSettings          # calendars only
arq app.workers.bots_worker.WorkerSettings          # meeting bots
arq app.workers.notifications_worker.WorkerSettings # digests + webhook renew
```

```bash
RUN_WORKERS=false pnpm dev:api
pnpm dev:worker
```

## Auth

- **Email/password:** `POST /api/v1/auth/register` · `POST /api/v1/auth/login` (web login UI)
- **OAuth:** Google / Microsoft (set keys in `.env`; Google includes `gmail.send` + PKCE)
- **Dev login:** `POST /api/v1/auth/dev-login` → `demo@meet.app` (non-production)
- JWT cookies `meet_access` / `meet_refresh` (web) or Bearer (mobile)

## Key env (see `.env.example`)

| Vars | Purpose |
|------|---------|
| `GOOGLE_*` / `MICROSOFT_*` | OAuth + calendar |
| `OPENAI_API_KEY` | Whisper, embeddings, RAG answers |
| `DEEPGRAM_API_KEY` / `DEEPGRAM_MODEL` | Live multi-speaker coach (`/coach`) |
| `ANTHROPIC_API_KEY` | NL scheduling |
| `RECALL_API_KEY` / `BOT_JOINER_MODE` | Live meeting join (`recall` / `simulated` / `auto`) |
| `GMAIL_SENDER_EMAIL` + `GMAIL_APP_PASSWORD` | Post-meeting email (or connected Google) |
| `API_URL` | Public HTTPS URL for calendar/Recall webhooks |
| `BOT_STORAGE_S3_*` | Optional recording upload (`boto3`) |
| `RATE_LIMIT_PER_MINUTE` | Soft API rate limit (Redis) |

## Docs

Formal product/engineering pack (as-built):

| Doc | Path |
|-----|------|
| Index | [`docs/README.md`](docs/README.md) |
| ARD | [`docs/ARD.md`](docs/ARD.md) |
| TRD | [`docs/TRD.md`](docs/TRD.md) |
| DDD | [`docs/DDD.md`](docs/DDD.md) |
| Database Design | [`docs/DATABASE_DESIGN.md`](docs/DATABASE_DESIGN.md) |
| API Specs | [`docs/API_SPEC.md`](docs/API_SPEC.md) |
| ADRs | [`docs/ADR/README.md`](docs/ADR/README.md) |
| Deployment | [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) |

Also: [`backend/README.md`](backend/README.md) · [`infrastructure/README.md`](infrastructure/README.md) · [`PRODUCT_STATUS.md`](PRODUCT_STATUS.md) · [`TODO.md`](TODO.md)

**Not 1M-user ready yet** — MVP/pilot scale; you own managed Postgres/Redis/Kafka/K8s when scaling.
