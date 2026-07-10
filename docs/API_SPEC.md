# API Specification — Meet `/api/v1`

**Base URL:** `{API_URL}/api/v1` (local default `http://localhost:3001/api/v1`)  
**Interactive OpenAPI:** `{API_URL}/docs` · ReDoc: `{API_URL}/redoc`  
**Version:** 1.0 (as-built)  
**Date:** 2026-07-10

This document summarizes the contract. Prefer the live OpenAPI schema for request/response schemas.

---

## 1. Conventions

| Item | Detail |
|------|--------|
| Format | JSON (`application/json`) unless noted |
| Auth | Cookie `meet_access` **or** header `Authorization: Bearer <accessToken>` |
| Refresh | Cookie `meet_refresh`; `POST /auth/refresh` |
| Errors | HTTP 4xx/5xx with JSON detail (FastAPI style) |
| Idempotency | Optional `Idempotency-Key` on mutating requests |
| Rate limit | Soft limit via Redis (`RATE_LIMIT_PER_MINUTE`, default 120) |
| Time | Prefer ISO-8601 UTC timestamps |

### Auth cookie names

| Cookie | Lifetime (approx.) | Purpose |
|--------|--------------------|---------|
| `meet_access` | 15 minutes | API access |
| `meet_refresh` | 30 days | Refresh access |

Production: `Secure` + `HttpOnly` + `SameSite=Lax`.

---

## 2. Health & ops

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/` | Public | API index |
| GET | `/health` | Public | Liveness |
| GET | `/health/ready` | Public | Readiness (DB + Redis) |
| GET | `/metrics` | Public | Prometheus-style counters |

---

## 3. Auth — `/auth`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/auth/status` | Public | Which integrations are configured |
| POST | `/auth/register` | Public | Email/password signup → JWT |
| POST | `/auth/login` | Public | Email/password login → JWT |
| GET | `/auth/google` | Public | Start Google OAuth |
| GET | `/auth/google/callback` | Public | OAuth callback |
| GET | `/auth/microsoft` | Public | Start Microsoft OAuth |
| GET | `/auth/microsoft/callback` | Public | OAuth callback |
| POST | `/auth/dev-login` | Public* | Demo user (`*non-production`) |
| POST | `/auth/refresh` | Refresh cookie | New access token/cookie |
| POST | `/auth/logout` | User | Clear cookies |
| GET | `/auth/me` | User | Current user + calendars + prefs |

### Example: register

```http
POST /api/v1/auth/register
Content-Type: application/json

{"email":"you@example.com","password":"••••••••","name":"You"}
```

### Example: login

```http
POST /api/v1/auth/login
Content-Type: application/json

{"email":"you@example.com","password":"••••••••"}
```

Response includes `accessToken` (and sets cookies for browser clients).

---

## 4. Users — `/users`

| Method | Path | Description |
|--------|------|-------------|
| PATCH | `/users/me` | Update profile |
| PATCH | `/users/me/preferences` | Scheduling preferences |
| GET | `/users/me/notification-preferences` | Get notification prefs |
| PUT | `/users/me/notification-preferences` | Update notification prefs |
| POST | `/users/me/mfa/setup` | Begin TOTP enrollment |
| POST | `/users/me/mfa/enable` | Confirm TOTP |
| GET | `/users/me/mfa/status` | MFA enabled? |
| GET | `/users/me/export` | GDPR data export |
| DELETE | `/users/me` | Delete account |

---

## 5. Calendars — `/calendars`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/calendars` | User | List connected calendars |
| GET | `/calendars/email-status` | User | Gmail/email config status |
| POST | `/calendars/connect/google` | User | Returns Google connect URL |
| POST | `/calendars/connect/outlook` | User | Returns Outlook connect URL |
| POST | `/calendars/webhooks/google` | Provider | Google push receiver |
| POST | `/calendars/webhooks/outlook` | Provider | Outlook push receiver |
| POST | `/calendars/{calendar_id}/sync` | User | Enqueue sync |
| POST | `/calendars/{calendar_id}/watch` | User | Register push subscription |
| PATCH | `/calendars/{calendar_id}` | User | Update calendar settings |
| DELETE | `/calendars/{calendar_id}` | User | Disconnect |

---

## 6. Events — `/events`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/events` | List (date range / calendar filters) |
| POST | `/events` | Create |
| PATCH | `/events/{event_id}` | Update |
| DELETE | `/events/{event_id}` | Delete |
| GET | `/events/{event_id}/conflicts` | Conflict check |
| POST | `/events/{event_id}/reschedule` | Move event |

---

## 7. Scheduling — `/scheduling`

| Method | Path | Description |
|--------|------|-------------|
| POST | `/scheduling/parse-request` | NL → `MeetingRequest` + intent |
| POST | `/scheduling/propose-times` | Slot proposals |
| GET | `/scheduling/availability` | User availability window |
| POST | `/scheduling/freebusy` | Multi-email free/busy |
| POST | `/scheduling/confirm` | Persist event from request |

### Typical flow

1. `POST /scheduling/parse-request` with `{ "text": "Meet Alice tomorrow afternoon for 30m" }`
2. `POST /scheduling/propose-times` with request id / constraints
3. `POST /scheduling/confirm` with chosen slot

---

## 8. Notifications — `/notifications`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/notifications` | List (`?unread=true` optional) |
| POST | `/notifications/{id}/read` | Mark one read |
| POST | `/notifications/read-all` | Mark all read |
| GET | `/notifications/stream` | **SSE** stream (Redis pub/sub) |

SSE: keep connection open; auth via cookie or token as supported by client.

---

## 9. Analytics — `/analytics`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/analytics/weekly` | Week summary |
| GET | `/analytics/meeting-requests` | Parse history |
| GET | `/analytics/audit` | Audit log |
| GET | `/analytics/digest` | Digest preview |
| POST | `/analytics/digest/send` | Trigger digest email |

---

## 10. Voice — `/voice` + WebSocket

| Method | Path | Description |
|--------|------|-------------|
| GET | `/voice/status` | STT/TTS availability |
| POST | `/voice/transcribe` | Multipart audio → text (Whisper) |
| POST | `/voice/speak` | Text → audio (ElevenLabs) |
| POST | `/voice/parse` | Voice text → scheduling parse |
| **WS** | `/voice/stream` | Streaming STT (Whisper chunks) |

WebSocket auth: `?token=<accessToken>` or `meet_access` cookie.  
Full path: `ws(s)://{host}/api/v1/voice/stream`.

---

## 10b. Live sales coach — `/coach` + WebSocket (Deepgram)

Multi-speaker live assist for sellers: stream mixed meeting audio, diarize speakers, RAG-answer client questions.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/coach/status` | Deepgram / RAG readiness |
| **WS** | `/coach/stream` | Live diarized STT + suggestions |

**Client → server**
- `{type:"start", encoding:"linear16", sampleRate:16000, channels:1, selfSpeakers?:number[]}`
- `{type:"label", speaker:0, role:"self"|"client", name?}`
- binary PCM16 frames
- `{type:"end"}`

**Server → client**
- `{type:"transcript", text, speaker, speakerLabel, isFinal}`
- `{type:"suggestion_pending", question, speaker}`
- `{type:"suggestion", question, answer, sources, speaker}`

Requires `DEEPGRAM_API_KEY`. Web UI: `/coach`.

---

## 11. Notes / RAG — `/notes`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/notes` | List notes |
| GET | `/notes/stats` | Index stats |
| POST | `/notes/ask` | RAG Q&A with sources |
| POST | `/notes/search` | Vector/keyword search |
| POST | `/notes/import` | Import text body |
| POST | `/notes/import-file` | Import `.md` / `.txt` |
| POST | `/notes` | Create note |
| GET | `/notes/{note_id}` | Get one |
| POST | `/notes/{note_id}/reindex` | Rebuild chunks/embeddings |
| DELETE | `/notes/{note_id}` | Delete |

### Example: ask

```http
POST /api/v1/notes/ask
Authorization: Bearer <token>
Content-Type: application/json

{"question":"What did we decide about the launch date?"}
```

---

## 12. Bots — `/bots`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/bots/status` | User | Bot feature flags / mode |
| POST | `/bots/webhooks/recall` | Recall secret | Lifecycle / transcript callbacks |
| GET | `/bots/fleet` | User | Fleet nodes |
| GET | `/bots/sessions` | User | List sessions |
| GET | `/bots/sessions/{session_id}` | User | Session detail |
| POST | `/bots/sessions` | User | Schedule bot (`meeting_url`, …) |
| POST | `/bots/sessions/{session_id}/cancel` | User | Cancel |
| POST | `/bots/sessions/{session_id}/ask` | User | Q&A on session transcript |

---

## 13. Slack — `/slack`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/slack/status` | — | Configured? |
| POST | `/slack/commands` | Slack signature | Slash command endpoint |
| POST | `/slack/dev-command` | Dev | Local without Slack |
| POST | `/slack/route` | User/dev | Alias into conversation router |

Supported commands (product): `/schedule`, `/my-schedule`, `/focus-mode`, `/check-availability`, `/ask`.

---

## 14. Conversation — `/conversation`

| Method | Path | Description |
|--------|------|-------------|
| POST | `/conversation/route` | Unified NL router (scheduling, notes, …) |

---

## 15. Webhook security

| Source | Mechanism |
|--------|-----------|
| Slack | Signing secret HMAC |
| Recall | Optional `RECALL_WEBHOOK_SECRET` / header check |
| Google / Outlook | Channel / subscription token validation |

Calendar and Recall webhooks require a **public HTTPS** `API_URL`.

---

## 16. Versioning & deprecation

- Current major surface: **`/api/v1`**.
- Express `apps/api` is **deprecated** and must not be used for new clients.
- Breaking changes require a new major path (`/api/v2`) or an ADR.
