# TODO — Full Product Build + Local Setup

Checklist to finish the product from `ENGINEERING_DOCUMENTATION.md` on top of the current MVP, **including meeting bots (manager + joiner)**, Teams, and scale path.

**Not in scope (by product decision):** CalDAV, SMS, SendGrid/SES. Email is **Gmail API** (or Gmail App Password). Calendar sync uses **Google/Outlook push webhooks** (+ delta fallback).

Use this as the source of truth for what **you must configure** vs what **we still need to code**.

---

## 0) How to run what already exists (MVP)

### Machine prerequisites

- [ ] **Node.js 20+** and **pnpm 9+**
- [ ] **Python 3.12+** (3.13 OK)
- [ ] **Docker Desktop** running
- [ ] Git

### One-time project setup

```bash
cd "C:\Users\pk\Documents\meet app"
pnpm setup
# or manually:
# docker compose up -d
# cd backend && python -m venv .venv && .venv\Scripts\activate
# pip install -e ".[dev]"
# pnpm db:migrate
# pnpm db:seed
```

### Daily run (3 terminals)

```bash
pnpm dev:api      # FastAPI http://localhost:3001
pnpm dev:web      # React  http://localhost:5173
pnpm dev:worker   # optional calendar sync worker
# optional:
pnpm dev:mobile
```

### Required `.env` for MVP (root `.env`)

Copy from `.env.example` and set:

| Variable | Required for | Notes |
|----------|--------------|-------|
| `DATABASE_URL` | Always | Must be Meet Docker: `postgresql://meet:meet@localhost:5433/meet_app` |
| `REDIS_URL` | Always | `redis://localhost:6381` |
| `JWT_SECRET` | Always | Long random string |
| `TOKEN_ENCRYPTION_KEY` | Calendar OAuth tokens | 32+ char secret |
| `API_URL` / `WEB_URL` | OAuth redirects | `http://localhost:3001` / `http://localhost:5173` |
| `GOOGLE_CLIENT_ID` / `SECRET` / `REDIRECT_URI` | Google login + calendar | Google Cloud Console OAuth client |
| `MICROSOFT_CLIENT_ID` / `SECRET` / `TENANT` / `REDIRECT_URI` | Outlook | Azure App Registration |
| `ANTHROPIC_API_KEY` | Better NLU | Without it → regex fallback |
| `OPENAI_API_KEY` | Whisper STT + embeddings | Optional for voice/RAG quality |
| `ELEVENLABS_API_KEY` / `VOICE_ID` | Cloud TTS | Optional (browser TTS works) |
| `SLACK_BOT_TOKEN` / `SLACK_SIGNING_SECRET` | Real Slack | Optional; use `/api/v1/slack/dev-command` locally |
| `RUN_WORKERS` | Scale-out | `false` on API when using `pnpm dev:worker` |

**Dev login (no OAuth):** `POST /api/v1/auth/dev-login` → user `demo@meet.app`

**Email / password (non-SSO):**
- `POST /api/v1/auth/register` `{ email, password, name? }`
- `POST /api/v1/auth/login` `{ email, password }`
- Login page supports Sign up / Log in forms

---

## 1) Accounts & consoles you must create (full product)

Tick these as you create them — code alone cannot finish integrations.

### Identity & calendars

- [ ] **Google Cloud project**
  - OAuth consent screen
  - OAuth client (Web) with redirect `http://localhost:3001/api/v1/auth/google/callback`
  - Enable **Google Calendar API**
  - Scopes: openid, email, profile, calendar, calendar.events
- [ ] **Microsoft Entra (Azure AD) app**
  - Redirect `http://localhost:3001/api/v1/auth/microsoft/callback`
  - Permissions: `Calendars.ReadWrite`, `User.Read`, `offline_access`
  - Client secret
- [ ] **Apple Sign In** (doc auth service — later)
- [ ] **Auth0** or equivalent (MFA / SSO / enterprise) — later milestone

### AI / speech / RAG

- [ ] **Anthropic** account + API key
- [ ] **OpenAI** account + API key (Whisper, embeddings, optional GPT)
- [ ] **ElevenLabs** account + voice ID
- [ ] **Pinecone** (or Weaviate / pgvector production) for advanced RAG
- [ ] Optional: **Deepgram** / self-hosted Whisper for streaming STT

### Communication bots

- [ ] **Slack app**
  - Slash commands: `/schedule`, `/my-schedule`, `/focus-mode`, `/check-availability`
  - Event subscriptions + Interactivity
  - Bot token scopes: `commands`, `chat:write`, `users:read`, …
  - Signing secret → `SLACK_SIGNING_SECRET`
- [ ] **Microsoft Teams app** (Bot Framework / Azure Bot)
  - Bot ID + password
  - Adaptive Cards messaging
- [ ] **Email (Gmail)**
  - Enable Gmail API + `gmail.send` on the Google OAuth client (reconnect accounts after scope add)
  - **Or** create a Gmail App Password → `GMAIL_SENDER_EMAIL` + `GMAIL_APP_PASSWORD`
  - Optional: dedicated mailbox `GMAIL_REFRESH_TOKEN` for system send
  - Inbound schedule-via-email later (Gmail watch) — not SendGrid/SES
- ~~Twilio SMS~~ skipped for now
- [ ] **Firebase / APNs / FCM** (mobile push) — optional

### Meeting bots (Bot Manager + Bot Joiner) — new subsystem

These are **not** in the MVP. You need meeting-platform credentials:

- [ ] **Google Meet** bot strategy
  - Prefer **Google Meet REST / conference records** where available, **or**
  - Headless browser joiner (Playwright) with a dedicated Google Workspace user
- [ ] **Zoom**
  - Zoom Marketplace app (Meeting SDK / Server-to-Server OAuth)
  - Scopes to create/join meetings & pull recordings/transcripts (as allowed)
- [ ] **Microsoft Teams meetings**
  - Graph permissions for online meetings + call records / transcripts
  - And/or Bot Framework meeting join (policy-dependent)
- [ ] **Dedicated bot identities**
  - Service accounts / licensed users the joiner will use (`bot-01@…`, `bot-02@…`)
  - Calendar invites must include the bot email (or dial-in / meeting URL injection)
- [ ] **Object storage** for recordings
  - S3 / Azure Blob / GCS bucket + credentials
- [ ] **Optional vendor shortcut**
  - Recall.ai / Fireflies-style API (faster than building joiners from scratch)
  - If using a vendor: API key + webhook secret only

### Infra for “real” deploy

- [ ] Cloud account (AWS / Azure / GCP)
- [ ] Managed Postgres + Redis
- [ ] Container registry (ECR/ACR/GCR)
- [ ] Domain + TLS certificates
- [ ] Observability: Datadog / Grafana Cloud / Azure Monitor / Sentry
- [ ] Secrets: Doppler / AWS Secrets Manager / Azure Key Vault

---

## 2) Remaining product build (code work)

Priority order for “whole product.” Check off as implemented.

### A — Meeting Bot platform (Bot Manager + Bot Joiner)

- [x] **Domain model**
  - `BotFleetNode`, `BotSession`, `BotRecording`, `BotTranscript`, `BotTranscriptSegment`
  - Statuses: `queued` → `joining` → `in_meeting` → `recording` → `processing` → `done` / `failed` / `cancelled`
- [x] **Bot Manager service** (`backend/app/services/bot_manager.py`)
  - Schedule a bot for a URL or calendar event
  - Fleet assignment (`local-sim-1`)
  - Cancel + list/detail APIs under `/api/v1/bots`
- [x] **Bot Joiner** (`backend/app/services/bot_joiner.py`)
  - Simulated joiner (default `BOT_JOINER_MODE=simulated`) — end-to-end demo
  - **Live join via Recall.ai** (`BOT_JOINER_MODE=recall` or `auto` + `RECALL_API_KEY`) for Zoom / Meet / Teams
  - Zoom / Meet adapters delegate to Recall when configured
  - Webhook: `POST /api/v1/bots/webhooks/recall`
  - arq job `run_bot_session` (+ inline kick for local demos)
- [x] **Post-meeting pipeline**
  - Persist recording + transcript segments
  - Auto-generate meeting notes → RAG index
  - Notify user (`bot.queued` / `bot.done` / `bot.failed`)
- [x] **Web UI** — `/bots` page (send bot, poll status, transcript)
- [x] **Live platform join** (Recall) — W1.1
- [ ] **Native Zoom Meeting SDK** (optional; Recall covers live join today)
- [ ] **S3 recording upload** — when `BOT_STORAGE_S3_*` set (code hook done; needs bucket + boto3)

### B — Bot / messaging expansion

- [x] Slack: `/check-availability`, `/ask` + unified router (`conversation_router`)
- [ ] Microsoft Teams bot + Adaptive Cards
- [x] **Post-meeting email** via Gmail API / Gmail App Password (after bot finishes)
- [ ] Inbound email → schedule flow (Gmail watch / Pub/Sub later — not SendGrid)
- [x] Unified “conversation router” — `POST /api/v1/conversation/route`

### C — Calendar & scheduling depth

- [x] Google/Outlook **webhooks** (push) + delta sync fallback
- ~~CalDAV provider~~ **Won’t do**
- [x] Multi-attendee free/busy (local Meet users) — `POST /scheduling/freebusy`
- [x] Recurring events — RRULE expand in conflicts; Outlook recurrence → RRULE
- [x] Travel buffer / lunch / DND / max-per-day enforced in `propose_times`
- [ ] Constraint solver upgrades (fairness, multi-day ranking polish)

### D — AI / speech / RAG

- [x] Streaming STT, client VAD, speaker-aware RAG, pgvector, doc import, session ask
- [ ] Full org-document connectors (Notion/Confluence/Drive OAuth)
- [ ] Eval harness / golden-set CI beyond unit tests
- [ ] Production diarization vendor (pyannote / Deepgram)

### E — Notifications

- [x] Post-meeting notes email (Gmail) — see §B
- [x] Preference routing (`/users/me/notification-preferences`)
- [ ] Mobile push (FCM/APNs)
- [x] Weekly digest preview/send + Monday cron worker

### G — Auth & security

- [x] MFA (TOTP) setup/enable endpoints
- [ ] SSO (SAML/OIDC via Auth0 or Entra)
- [ ] Apple OAuth
- [x] OAuth state + PKCE (Google) / state (Microsoft)
- [x] Rate limit middleware + Idempotency-Key middleware
- [x] GDPR export/delete (`GET/DELETE /users/me/export`, `/users/me`)
- [ ] Audit log UI polish

### I — Platform / 100K-user path (code prep)

- [x] Split workers: `sync_worker`, `bots_worker`, `notifications_worker` (+ default all-in-one)
- [x] Soft API rate limits (Redis); edge WAF still infra
- [ ] Kafka (infra — you provision; code can enqueue later)
- [x] S3 recording upload hook when `BOT_STORAGE_S3_*` set
- [ ] Load tests (k6/Locust)
- [ ] Production K8s (infra)

### J — Quality

- [ ] API integration tests
- [ ] E2E (Playwright) for schedule + OAuth happy path
- [ ] Bot joiner smoke tests (staging meetings)
- [ ] Load + chaos for sync queue

---

## 3) Suggested build waves

| Wave | Goal | You set up | We build |
|------|------|------------|----------|
| **W0** | Stable MVP ops | Google/MS/Anthropic keys, correct `DATABASE_URL` | Bugfixes, tests |
| **W1** | Meeting bots v1 | Zoom **or** Meet bot identity + S3 | Bot Manager + one Joiner + notes pipeline **(DONE — simulated joiner live; Zoom/Meet/Recall adapters stubbed)** |
| **W2** | Comms | Slack prod, Teams bot, **Gmail post-meeting email** | Teams + richer Slack; inbound Gmail later |
| **W3** | Calendar depth | Public API + Google/Outlook **webhooks** | Recurrence, free/busy (no CalDAV) |
| **W4** | Enterprise AI | Pinecone, diarization keys | Streaming STT, advanced RAG, in-meeting AI |
| **W5** | Scale | Cloud Postgres/Redis/K8s | Split services, load tests, monitoring |

---

## 4) New env vars (add when building bots)

```bash
# Meeting bots
BOT_MANAGER_ENABLED=true
BOT_JOINER_ENABLED=true
BOT_STORAGE_S3_BUCKET=
BOT_STORAGE_S3_REGION=
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=

# Zoom (example)
ZOOM_ACCOUNT_ID=
ZOOM_CLIENT_ID=
ZOOM_CLIENT_SECRET=
ZOOM_WEBHOOK_SECRET=

# Teams meetings
TEAMS_BOT_APP_ID=
TEAMS_BOT_APP_PASSWORD=

# Optional vendor
RECALL_API_KEY=
RECALL_WEBHOOK_SECRET=
RECALL_REGION=us-west-2

# Gmail outbound (post-meeting notes) — no SendGrid/SES
EMAIL_ENABLED=true
GMAIL_SENDER_EMAIL=
GMAIL_APP_PASSWORD=
GMAIL_REFRESH_TOKEN=
POST_MEETING_EMAIL_ATTENDEES=true

# Push (optional later)
FCM_SERVER_KEY=
```

---

## 5) Definition of done (full product)

- [ ] User can schedule via web, mobile, voice, Slack, Teams, and email
- [ ] Google + Outlook sync reliably with **push webhooks** (+ delta fallback)
- [ ] User can send a **meeting bot** that joins Meet/Zoom/Teams, records, transcribes, writes notes, and **emails notes via Gmail**
- [ ] Notifications across in-app, Gmail, Slack (push optional)
- [ ] MFA/SSO available for enterprise
- [ ] Staging deploy with monitoring + load test report
- [ ] Documented runbooks for bot fleet and calendar sync

---

## 6) Immediate next action

1. Fill **Section 0** `.env` and confirm `pnpm dev:api` + `pnpm dev:web` work.  
2. Create **Google + Microsoft + Anthropic** keys (minimum for real calendars + NLU).  
3. Decide meeting-bot approach: **build joiners** vs **Recall.ai-style vendor**.  
4. Start **Wave W1** (Bot Manager + first Joiner).

When you say **start W1**, implementation begins with Bot Manager APIs + schema + one meeting platform joiner.
