# Product Status — Meet AI Calendar Assistant

**Compared to:** `ENGINEERING_DOCUMENTATION.md` (enterprise design for 10M+ users / 100K+ syncs/sec)  
**What this repo is today:** a working **MVP / modular monolith** that covers the core product loop, not the full scale architecture.

---

## One-line verdict

You have a **usable AI scheduling product** (web + mobile + FastAPI) for demos and early users — **not** yet a system that can serve **100,000 concurrent production users** with the reliability/scale targets in the engineering doc.

---

## Architecture: design vs built

| Layer (doc) | Designed for 100K+ users | Built now |
|-------------|--------------------------|-----------|
| Backend | 9+ microservices, API gateway | **Single FastAPI app** (`backend/`) |
| Data | Postgres + Redis Cluster + Kafka + Elasticsearch + Pinecone | **Postgres + Redis** (single instances via Docker Compose) |
| Queue | Apache Kafka | **Redis + arq** (calendar sync jobs) |
| Auth | Auth0 / OIDC / MFA / SSO | **Custom JWT** (cookies + Bearer), email/password signup, Google/Microsoft OAuth |
| Vector / RAG | Pinecone | **pgvector** (+ JSON fallback); OpenAI embeddings or hash-256 |
| Deploy | K8s multi-region, autoscaling, mesh | **Blueprints only** (K8s/Terraform stubs) + local Docker |
| Frontend | Full design system, a11y, mobile-first polish | **React web** + **Expo mobile** (functional, not enterprise-polished) |

---

## What is built (working today)

### Product features

| Area | Status | Notes |
|------|--------|-------|
| Natural-language scheduling | Done | Claude NLU + regex fallback; parse → conflicts → propose times → confirm |
| Google Calendar | Done | OAuth login/connect, delta sync worker |
| Outlook / Microsoft 365 | Done | OAuth + Graph sync |
| Events CRUD | Done | Create/update/delete, conflict detection, reschedule |
| Focus blocks | Done | Via scheduling intent + event flag |
| Work hours / preferences | Done | User settings + scheduling preferences |
| Weekly insights | Done | Meeting vs focus hours, simple recommendations |
| Meeting request history | Done | Stored + analytics list |
| Notifications | Done | List/read + SSE stream over Redis pub/sub |
| Voice (web) | Done | Browser STT, Whisper, **WS stream + VAD**, TTS; schedule or ask-notes |
| Meeting notes + RAG | Done | Generate/index, **pgvector**/JSON, citations, import files, session ask |
| Slack bot | Done | `/schedule`, `/my-schedule`, `/focus-mode` (+ local dev command) |
| Meeting bots (W1 / W1.1) | Done | Bot Manager + simulated/Recall joiner; Gmail notes email; speaker chunks |
| Calendar push webhooks | Done | Google `events.watch` + Outlook Graph subscriptions (needs public `API_URL`) |
| Web dashboard | Done | Calendar, Schedule, Voice, Notes, Bots, Insights, Settings, Alerts |
| Mobile app | Done (MVP) | Expo: demo auth, calendar list, NL schedule |
| Email/password auth | Done | `POST /auth/register` + `/auth/login`; login UI signup form |
| Dev login | Done | `demo@meet.app` when not in production |

### Engineering / ops (MVP level)

| Area | Status | Notes |
|------|--------|-------|
| FastAPI API (`/api/v1`) | Done | Auth, calendars, events, scheduling, users, notifications, analytics, voice, notes, Slack, health, metrics |
| SQLAlchemy models | Done | Mirrors original Prisma schema |
| Alembic + `create_all` | Done | Schema bootstrap for empty DBs |
| Sync worker | Done | Standalone arq process; `RUN_WORKERS=false` on API |
| Docker Compose | Done | Postgres `:5433`, Redis `:6381` |
| CI | Partial | GitHub Actions for FastAPI tests + web build |
| Infra blueprints | Stub | K8s manifests, Terraform ECR, Prometheus `/metrics` |
| Tests | Thin | NLU unit tests; not full E2E / load suite |

---

## What is remaining (vs original design)

### Must-have before “real” multi-tenant product

- Production hardening: secrets management, rate limits at edge, WAF, proper logging/APM
- Full OAuth hardening (state CSRF, token rotation audits, revoke flows)
- Idempotency + rate limits parity across all mutating routes (partially designed earlier)
- Real multi-calendar attendee free/busy (cross-user / external calendars)
- Recurring events with exceptions
- Email / SMS / push: **Gmail post-meeting email** built; SMS/SendGrid out of scope; push still open
- CalDAV: **won’t do** (Google + Outlook only)

- Accessibility (WCAG), polished mobile UX, App Store / Play release pipeline
- Backup, migrations runbook, staging environment

### Scale path to ~100K users (not started as production systems)

| Capability | Doc target | Gap |
|------------|------------|-----|
| Horizontal API | Many replicas behind gateway | Single process locally; K8s YAML is a sketch |
| Sync throughput | 100K syncs/sec | One Redis queue, low concurrency |
| Event bus | Kafka | Not present |
| Cache | Redis Cluster | Single Redis |
| Search | Elasticsearch | Not present |
| Vectors | Pinecone | **pgvector** column + JSON cosine fallback |
| Auth platform | Auth0 + MFA + SSO | Custom JWT only |
| Observability | Full APM, tracing, SLOs | Metrics stub only |
| Multi-region / DR | RTO &lt;5m, RPO &lt;1m | Not implemented |
| Load / chaos testing | Required for 100K | Not implemented |

### Features from the doc still missing

- ~~CalDAV~~ skipped — Google + Outlook cover product needs
- Microsoft Teams bot
- Jira / Notion / Confluence / GitHub
- Meeting recording + multi-speaker diarization
- Advanced RAG over org documents
- Team availability heatmaps / org analytics
- Meeting room automation, travel buffers as first-class product
- In-meeting AI assistant
- Custom enterprise scheduling rule engine
- End-to-end encryption of calendar payloads (beyond token encryption at rest)

---

## Honest capacity estimate (this codebase)

| Scenario | Realistic? |
|----------|------------|
| Local demo / friends & family | Yes |
| Small pilot (tens–low hundreds of users) | Yes, with managed Postgres/Redis and one API + worker |
| Startup beta (thousands) | Possible after hardening, monitoring, and horizontal API/workers |
| **100,000 concurrent / enterprise SLA** | **No** — needs the deferred platform work above |

**Code upgrades landed (this wave):** rate limits + idempotency, OAuth state/PKCE, MFA TOTP, GDPR export/delete, free/busy + RRULE conflicts, DND/travel/max-day proposer, conversation router, richer Slack, notification prefs, weekly digest, split workers, S3 recording hook.

---

## Suggested next milestones

1. **Stabilize MVP** — E2E tests, fix remaining API edge cases, production `.env` / deploy one region  
2. **Pilot scale** — managed Postgres, Redis, API + worker replicas, real OAuth keys, basic APM  
3. **Platform split** — extract sync/speech/bot workers; add Kafka only when queue volume demands it  
4. **Enterprise features** — Teams, MFA/SSO, compliance, advanced RAG (not CalDAV)

---

## Repo map (current)

```
backend/          FastAPI + SQLAlchemy + arq worker
apps/web/         React dashboard
apps/mobile/      Expo MVP
libs/shared/      Shared Zod types (web/mobile)
infrastructure/   K8s / Terraform / monitoring blueprints
_archived/        Old Express/Prisma code (reference only)
apps/api/         Deprecated Express leftover (do not use)
```

**Run locally:** `pnpm setup` → `pnpm dev:api` + `pnpm dev:web`

---

*Last updated: July 2026 — reflects FastAPI rewrite + Phases 0–4 feature set.*
