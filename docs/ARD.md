# Architecture Requirements Document (ARD)

**Product:** Meet — AI Calendar Assistant  
**Version:** 1.0 (as-built MVP)  
**Date:** 2026-07-10  
**Status:** Reflects the current codebase, not the full 100K+/1M-user target architecture

---

## 1. Purpose

This ARD defines the architectural requirements that the Meet system must satisfy: business drivers, stakeholders, quality attributes, constraints, and the target architecture style for the **built product**.

## 2. Business context

### 2.1 Problem

Professionals waste time coordinating meetings across Google Calendar and Outlook, capturing notes after calls, and answering “what did we decide?” questions. Meet automates scheduling via natural language, joins meetings as a bot, and indexes notes for retrieval.

### 2.2 Goals (MVP / pilot)

| ID | Goal | Success measure |
|----|------|-----------------|
| G1 | Schedule meetings from natural language | Parse → propose → confirm creates a calendar event |
| G2 | Sync Google and Outlook calendars | Delta sync keeps local events current |
| G3 | Capture meeting content | Bot session produces transcript + meeting note |
| G4 | Answer questions from past meetings | RAG ask returns answer with note citations |
| G5 | Multi-client access | Web dashboard + Expo mobile + Slack commands |
| G6 | Notify users of important events | In-app notifications (SSE) + optional Gmail |

### 2.3 Non-goals (explicit)

- CalDAV / Apple Calendar (Google + Outlook only)
- SendGrid / SES / SMS as primary channels (Gmail only for email)
- Full enterprise SSO / Auth0 (custom JWT + OAuth)
- Multi-region active-active at 1M users (out of current scope)
- Kafka-based event bus (Redis + arq for now)

## 3. Stakeholders

| Stakeholder | Interest |
|-------------|----------|
| End user | Fast scheduling, fewer calendar conflicts, searchable notes |
| Product owner | Core loop demoable; clear path to harden for production |
| Backend engineer | Modular monolith, clear workers, env-driven integrations |
| Ops / deployer | Compose for local; Dockerfiles + K8s stubs for later |
| Compliance (future) | GDPR export/delete hooks; encrypted OAuth tokens at rest |

## 4. System context

```
┌─────────────┐  ┌─────────────┐  ┌─────────────┐
│  Web (Vite) │  │ Expo Mobile │  │ Slack App   │
└──────┬──────┘  └──────┬──────┘  └──────┬──────┘
       │                │                │
       └────────────────┼────────────────┘
                        ▼
              ┌───────────────────┐
              │  FastAPI /api/v1  │
              │  (+ optional WS)  │
              └─────────┬─────────┘
         ┌──────────────┼──────────────┐
         ▼              ▼              ▼
   PostgreSQL+     Redis (cache,    External APIs
   pgvector        arq, SSE pub)    (Google, MS Graph,
                                    Anthropic, OpenAI,
                                    Recall, ElevenLabs,
                                    Gmail, optional S3)
         ▲
         │
   arq workers (sync / bots / notifications)
```

## 5. Architectural style

| Decision | Choice |
|----------|--------|
| Application style | **Modular monolith** (single FastAPI process + split arq workers) |
| API style | REST under `/api/v1`; one WebSocket (`/voice/stream`); SSE for notifications |
| Persistence | PostgreSQL (system of record) + Redis (ephemeral) |
| Async work | Redis queue via **arq** |
| Frontends | SPA (React) + Expo; BFF not required — clients call API directly |
| Integration | OAuth2 for calendars; webhooks for push sync and Recall |

## 6. Quality attribute requirements

| Attribute | Requirement (MVP) | Current approach |
|-----------|-------------------|------------------|
| **Availability** | Dev/pilot: single-region OK | Compose Postgres/Redis; API restartable |
| **Performance** | Interactive API &lt; ~2s for CRUD; NL parse depends on LLM | Sync/bots offloaded to workers |
| **Scalability** | Tens–low hundreds of concurrent users | Horizontal API + split workers possible; not load-tested for 1M |
| **Security** | Auth required for user data; secrets in env | JWT cookies/Bearer; bcrypt; AES-GCM token encryption; rate limit; webhook secrets |
| **Privacy** | User can export/delete account | `/users/me/export`, `DELETE /users/me` |
| **Observability** | Basic health + counters | `/health`, `/health/ready`, `/metrics` |
| **Maintainability** | Clear domains under `backend/app/` | Endpoints / services / workers / models |
| **Extensibility** | New channels via conversation router | Slack + `/conversation/route` share NLU |

## 7. Constraints

1. **Language/runtime:** Python 3.12+ for API; Node 20+ for web/mobile tooling.
2. **Calendar providers:** Google Calendar API + Microsoft Graph only.
3. **Email:** Gmail (OAuth `gmail.send`, app password SMTP, or refresh token) — no SES/SendGrid.
4. **Meeting join:** Recall.ai for live Zoom/Meet/Teams; simulated mode for local demos.
5. **Vector store:** pgvector preferred; JSON embedding fallback if extension unavailable.
6. **Public URL:** Calendar push and Recall webhooks require HTTPS `API_URL` (not localhost).
7. **Deprecated:** Express `apps/api` is not the active backend.

## 8. Deployment topology (required capabilities)

| Environment | Minimum |
|-------------|---------|
| Local | Docker Compose (Postgres :5433, Redis :6381) + API :3001 + Web :5173 |
| Pilot | Managed Postgres + Redis; containerized API + ≥1 worker; public HTTPS API |
| Future scale | Split workers, object storage for recordings, edge rate limits, APM (see Deployment doc) |

## 9. Risks & assumptions

| Risk / assumption | Mitigation / note |
|-------------------|-------------------|
| LLM latency/cost | Anthropic for NLU; OpenAI for STT/embeddings; regex fallback for parse |
| Recall dependency | `BOT_JOINER_MODE=simulated` for demos without Recall |
| Webhook reachability | Document tunnel/ngrok for local push testing |
| MFA not enforced at login | TOTP setup exists; enforcement is a follow-up |
| Single Redis/Postgres | Fine for MVP; operator owns HA when scaling |

## 10. Traceability

| ARD section | Detailed in |
|-------------|-------------|
| Goals G1–G6 | TRD functional requirements |
| Domain boundaries | DDD |
| Interfaces | API Specs |
| Style & trade-offs | ADRs |
| Topology & runbooks | Deployment Document |
