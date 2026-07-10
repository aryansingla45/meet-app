# Technical Requirements Document (TRD)

**Product:** Meet — AI Calendar Assistant  
**Version:** 1.0 (as-built)  
**Date:** 2026-07-10  
**Companion:** [ARD](./ARD.md) · [API Specs](./API_SPEC.md) · [DDD](./DDD.md)

---

## 1. Scope

This TRD specifies functional and non-functional requirements implemented (or partially implemented) in the current Meet codebase. Requirements marked **Partial** or **Future** are called out explicitly.

## 2. System overview

| Component | Technology | Responsibility |
|-----------|------------|----------------|
| API | FastAPI (`backend/`) | Auth, calendars, events, scheduling, bots, notes, voice, Slack, analytics |
| Workers | arq + Redis | Calendar sync, bot sessions, webhook renew, weekly digests |
| Web | React + Vite (`apps/web`) | Dashboard UI |
| Mobile | Expo (`apps/mobile`) | MVP calendar + NL schedule |
| DB | PostgreSQL 15 + pgvector | Persistent domain data + embeddings |
| Cache/queue | Redis 7 | Sessions/state, rate limits, arq, SSE pub/sub |

Base URL: `{API_URL}/api/v1` (default `http://localhost:3001/api/v1`).

## 3. Functional requirements

### 3.1 Identity & access (FR-AUTH)

| ID | Requirement | Status | Implementation |
|----|-------------|--------|----------------|
| FR-AUTH-01 | Register with email + password | Done | `POST /auth/register`; bcrypt `password_hash` |
| FR-AUTH-02 | Login with email + password | Done | `POST /auth/login`; JWT cookies + `accessToken` |
| FR-AUTH-03 | Google OAuth login | Done | `/auth/google` + callback; PKCE/state in Redis |
| FR-AUTH-04 | Microsoft OAuth login | Done | `/auth/microsoft` + callback |
| FR-AUTH-05 | Refresh / logout | Done | `POST /auth/refresh`, `POST /auth/logout` |
| FR-AUTH-06 | Bearer auth for mobile/API clients | Done | `Authorization: Bearer` |
| FR-AUTH-07 | Dev login (non-prod) | Done | `POST /auth/dev-login` |
| FR-AUTH-08 | Optional TOTP MFA setup | Partial | Setup/enable/status; **not enforced at login** |
| FR-AUTH-09 | GDPR export / account delete | Done | `GET /users/me/export`, `DELETE /users/me` |
| FR-AUTH-10 | Rate limiting | Done | Redis; `RATE_LIMIT_PER_MINUTE` |
| FR-AUTH-11 | Idempotency for mutating requests | Done | `Idempotency-Key` middleware |

### 3.2 Calendars (FR-CAL)

| ID | Requirement | Status | Implementation |
|----|-------------|--------|----------------|
| FR-CAL-01 | Connect Google Calendar | Done | OAuth connect + token encrypt at rest |
| FR-CAL-02 | Connect Outlook / M365 | Done | Microsoft Graph OAuth |
| FR-CAL-03 | List / patch / delete calendars | Done | `/calendars` |
| FR-CAL-04 | On-demand sync | Done | Enqueues `sync_calendar` |
| FR-CAL-05 | Push webhooks (Google + Outlook) | Done | Needs public HTTPS `API_URL` + `/watch` |
| FR-CAL-06 | Webhook renewal | Done | Cron `renew_webhooks` |
| FR-CAL-07 | CalDAV | Won’t do | Out of scope |

### 3.3 Events & scheduling (FR-SCH)

| ID | Requirement | Status | Implementation |
|----|-------------|--------|----------------|
| FR-SCH-01 | Events CRUD | Done | `/events` |
| FR-SCH-02 | Conflict detection | Done | Incl. RRULE expansion basics |
| FR-SCH-03 | Reschedule event | Done | `POST /events/{id}/reschedule` |
| FR-SCH-04 | NL parse scheduling request | Done | Anthropic + regex fallback; `MeetingRequest` |
| FR-SCH-05 | Propose times | Done | DND, travel buffer, lunch, max/day |
| FR-SCH-06 | Confirm → create event | Done | `POST /scheduling/confirm` |
| FR-SCH-07 | Free/busy for emails | Done | `POST /scheduling/freebusy` |
| FR-SCH-08 | Availability query | Done | `GET /scheduling/availability` |
| FR-SCH-09 | Focus blocks | Done | Intent + `is_focus_block` |
| FR-SCH-10 | User scheduling preferences | Done | `/users/me/preferences` |

### 3.4 Meeting bots (FR-BOT)

| ID | Requirement | Status | Implementation |
|----|-------------|--------|----------------|
| FR-BOT-01 | Schedule bot for meeting URL | Done | `POST /bots/sessions` |
| FR-BOT-02 | Simulated join (local) | Done | `BOT_JOINER_MODE=simulated` |
| FR-BOT-03 | Live join via Recall | Done | Zoom/Meet/Teams when `RECALL_API_KEY` set |
| FR-BOT-04 | Recall webhook finalize | Done | `/bots/webhooks/recall` |
| FR-BOT-05 | Transcript + segments | Done | `BotTranscript` / `BotTranscriptSegment` |
| FR-BOT-06 | Auto meeting note + RAG index | Done | Post-session pipeline |
| FR-BOT-07 | Ask questions on session | Done | `POST /bots/sessions/{id}/ask` |
| FR-BOT-08 | Optional recording to S3 | Partial | When AWS + bucket configured |
| FR-BOT-09 | Post-meeting email via Gmail | Done | Attendees optional via env |

### 3.5 Notes & RAG (FR-NOTE)

| ID | Requirement | Status | Implementation |
|----|-------------|--------|----------------|
| FR-NOTE-01 | Create / list / get / delete notes | Done | `/notes` |
| FR-NOTE-02 | Import text / file | Done | `/import`, `/import-file` |
| FR-NOTE-03 | Chunk + embed | Done | OpenAI embeddings or hash fallback |
| FR-NOTE-04 | Vector search | Done | pgvector or JSON cosine |
| FR-NOTE-05 | Ask with citations | Done | `POST /notes/ask` |
| FR-NOTE-06 | Reindex note | Done | `POST /notes/{id}/reindex` |

### 3.6 Voice (FR-VOICE)

| ID | Requirement | Status | Implementation |
|----|-------------|--------|----------------|
| FR-VOICE-01 | Upload transcribe (Whisper) | Done | `POST /voice/transcribe` |
| FR-VOICE-02 | Streaming STT WebSocket | Done | `WS /voice/stream` + client VAD |
| FR-VOICE-03 | TTS | Done | ElevenLabs `POST /voice/speak` |
| FR-VOICE-04 | Voice → schedule parse | Done | `POST /voice/parse` |
| FR-VOICE-05 | Capability status | Done | `GET /voice/status` |

### 3.7 Notifications & analytics (FR-NOTIF)

| ID | Requirement | Status | Implementation |
|----|-------------|--------|----------------|
| FR-NOTIF-01 | List / mark read | Done | `/notifications` |
| FR-NOTIF-02 | Real-time stream | Done | SSE `/notifications/stream` |
| FR-NOTIF-03 | Notification preferences | Done | `/users/me/notification-preferences` |
| FR-NOTIF-04 | Weekly analytics | Done | `/analytics/weekly` |
| FR-NOTIF-05 | Weekly digest email | Done | Cron + `/analytics/digest*` |
| FR-NOTIF-06 | Audit log view | Done | `/analytics/audit` |
| FR-NOTIF-07 | SMS / push mobile | Future | Out of current scope |

### 3.8 Channels (FR-CH)

| ID | Requirement | Status | Implementation |
|----|-------------|--------|----------------|
| FR-CH-01 | Slack slash commands | Done | `/schedule`, `/my-schedule`, `/focus-mode`, `/check-availability`, `/ask` |
| FR-CH-02 | Unified conversation router | Done | `/conversation/route` (+ Slack `/route`) |
| FR-CH-03 | Web dashboard pages | Done | Calendar, Schedule, Voice, Notes, Bots, Insights, Settings, Alerts |
| FR-CH-04 | Mobile MVP | Done | Demo auth, calendar, NL schedule |

## 4. Non-functional requirements

| ID | Category | Requirement | Status |
|----|----------|-------------|--------|
| NFR-01 | Compatibility | Python 3.12+, Node 20+, Postgres 15, Redis 7 | Done |
| NFR-02 | API contract | OpenAPI via FastAPI `/docs` | Done |
| NFR-03 | Health | Liveness + readiness (DB+Redis) | Done |
| NFR-04 | Metrics | Prometheus-style `/metrics` | Done (basic counters) |
| NFR-05 | Secrets | No secrets in repo; `.env` / env injection | Done |
| NFR-06 | Token security | OAuth tokens encrypted at rest (`TOKEN_ENCRYPTION_KEY`) | Done |
| NFR-07 | CORS | Allow web + Expo origins | Done |
| NFR-08 | Logging | Structured logging for API/workers | Partial |
| NFR-09 | HA / multi-AZ | Managed HA DB/Redis | Operator-owned |
| NFR-10 | Load | Sustained 1M users | Not met — MVP/pilot only |
| NFR-11 | A11y / App Store | WCAG + store pipelines | Future |
| NFR-12 | Tests | Unit coverage for NLU; CI for API + web build | Partial |

## 5. Data requirements

| Entity group | Store | Notes |
|--------------|-------|-------|
| Users, calendars, events, prefs | Postgres | System of record |
| Meeting notes, knowledge chunks | Postgres + pgvector | Embeddings for RAG |
| Bot sessions, transcripts, recordings | Postgres (+ optional S3 URI) | |
| Notifications, audit, idempotency | Postgres | |
| OAuth state, rate limits, SSE fanout, arq jobs | Redis | Ephemeral |

Schema bootstrap: Alembic + `ensure_schema.py` / `create_all` for empty DBs.

## 6. Integration requirements

| System | Required for | Auth |
|--------|--------------|------|
| Google OAuth + Calendar + Gmail | Login, sync, email | Client ID/secret; scopes incl. calendar + `gmail.send` |
| Microsoft identity + Graph | Login, Outlook sync | Client ID/secret/tenant |
| Anthropic | NL scheduling | API key |
| OpenAI | Whisper, embeddings, RAG answers | API key |
| ElevenLabs | TTS | API key + voice ID |
| Recall.ai | Live bot join | API key + webhook secret |
| Slack | Slash commands | Bot token + signing secret |
| AWS S3 | Optional recordings | Access keys + bucket |

## 7. Interface requirements

- REST JSON over HTTPS (HTTP OK for local).
- Cookies: `meet_access` (short), `meet_refresh` (long); HttpOnly; Secure in production.
- WebSocket: binary/audio stream for STT; auth via query `token` or cookie.
- SSE: notification stream; Redis pub/sub backend.
- Webhooks: Google, Outlook, Recall — must be publicly reachable.

## 8. Worker requirements

| Job | Trigger | Outcome |
|-----|---------|---------|
| `sync_calendar` | API enqueue / webhook | Upsert events from provider |
| `run_bot_session` | Schedule bot | Join → transcript → note/RAG → notify/email |
| `renew_webhooks` | Cron 00/06/12/18:15 | Renew expiring watches |
| `send_weekly_digests` | Cron Mon 09:00 | Email opted-in users |

Split worker modules supported for scale-out (see Deployment).

## 9. Acceptance criteria (MVP)

1. User can register/login and connect at least one Google or Outlook calendar.
2. User can schedule via NL and see the event on the calendar UI.
3. With Recall (or simulated mode), a bot session produces a note searchable via `/notes/ask`.
4. Health endpoints report ready when Postgres and Redis are up.
5. Web app loads against local API without Express `apps/api`.

## 10. Out of scope

CalDAV; SES/SendGrid/SMS; Auth0; Kafka (current); multi-region active-active; full MFA login gate; production load certification.
