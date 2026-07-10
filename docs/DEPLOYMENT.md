# Deployment Document — Meet

**Version:** 1.0  
**Date:** 2026-07-10  
**Audience:** Developers and operators deploying the as-built MVP/pilot stack

---

## 1. Overview

| Layer | What runs |
|-------|-----------|
| Data | PostgreSQL 15 + pgvector, Redis 7 |
| API | FastAPI (`uvicorn app.main:app`) on port **3001** |
| Workers | arq (sync / bots / notifications) |
| Web | Vite static build (nginx) or `pnpm dev:web` on **5173** |
| Mobile | Expo (points at `EXPO_PUBLIC_API_URL`) |

**Not included in Compose today:** API and web containers are optional via Dockerfiles; default local flow runs API/web on the host against Compose data services.

Scale posture: **MVP / pilot**. Not certified for 1M users. You own managed DB/Redis/HA when going beyond demos.

---

## 2. Prerequisites

| Tool | Version |
|------|---------|
| Docker / Docker Compose | Recent |
| Python | 3.12+ |
| Node.js | 20+ |
| pnpm | 9.x (via Corepack) |
| Public HTTPS URL | Required for calendar push + Recall webhooks |

---

## 3. Local development deployment

### 3.1 Start data plane

```bash
docker compose up -d
```

| Service | Host port | Credentials |
|---------|-----------|-------------|
| Postgres | **5433** → 5432 | `meet` / `meet` / DB `meet_app` |
| Redis | **6381** → 6379 | no password (local) |

### 3.2 Configure environment

```bash
cp .env.example .env
```

Minimum:

```env
DATABASE_URL=postgresql://meet:meet@localhost:5433/meet_app?schema=public
REDIS_URL=redis://localhost:6381
API_PORT=3001
API_URL=http://localhost:3001
WEB_URL=http://localhost:5173
JWT_SECRET=<long-random>
TOKEN_ENCRYPTION_KEY=<32-byte-hex-or-configured-key>
```

Add provider keys as needed (Google, Microsoft, Anthropic, OpenAI, Recall, Slack, Gmail). See `.env.example`.

### 3.3 Install & migrate

```bash
pnpm setup
# or: install deps, then
pnpm db:migrate
pnpm db:seed   # optional demo user
```

### 3.4 Run processes

**Terminal A — API**

```bash
pnpm dev:api
# embeds workers if RUN_WORKERS=true (default in .env.example)
```

**Terminal B — Web**

```bash
pnpm dev:web
```

**Optional — dedicated workers**

```bash
RUN_WORKERS=false pnpm dev:api
pnpm dev:worker
# or split:
# arq app.workers.sync_worker.WorkerSettings
# arq app.workers.bots_worker.WorkerSettings
# arq app.workers.notifications_worker.WorkerSettings
```

### 3.5 Verify

| Check | URL |
|-------|-----|
| Web | http://localhost:5173 |
| Health | http://localhost:3001/api/v1/health |
| Ready | http://localhost:3001/api/v1/health/ready |
| OpenAPI | http://localhost:3001/docs |

---

## 4. Container images

### 4.1 API

```bash
docker build -t meet-api:local ./backend
docker run --rm -p 3001:3001 --env-file .env meet-api:local
```

- Image: `backend/Dockerfile` (Python 3.12-slim, uvicorn `:3001`)
- Ensure `DATABASE_URL` / `REDIS_URL` reach Compose from the container network (use service hostnames if on the same Compose network).

### 4.2 Web

```bash
docker build -t meet-web:local -f apps/web/Dockerfile .
docker run --rm -p 8080:80 meet-web:local
```

- Multi-stage: pnpm build → nginx `:80`
- Configure API base URL for the SPA build as required by the web app env at build time.

### 4.3 Compose data only (current)

`docker-compose.yml` defines **postgres** + **redis** only. Extending Compose with `api` / `web` / `worker` services is recommended for pilot (sample sketch):

```yaml
# Illustrative — not in repo by default
services:
  api:
    build: ./backend
    ports: ["3001:3001"]
    env_file: .env
    environment:
      DATABASE_URL: postgresql://meet:meet@postgres:5432/meet_app
      REDIS_URL: redis://redis:6379
      RUN_WORKERS: "false"
    depends_on:
      postgres: { condition: service_healthy }
      redis: { condition: service_healthy }
  worker:
    build: ./backend
    command: arq app.workers.sync.WorkerSettings
    env_file: .env
    environment:
      DATABASE_URL: postgresql://meet:meet@postgres:5432/meet_app
      REDIS_URL: redis://redis:6379
    depends_on: [api]
```

---

## 5. Pilot / production checklist

### 5.1 Infrastructure

| Item | Guidance |
|------|----------|
| Postgres | Managed (e.g. Azure Flexible Server, RDS, Cloud SQL) with **pgvector**; automated backups |
| Redis | Managed; persistence if you rely on queue durability |
| Secrets | Vault / cloud secret manager — never commit `.env` |
| TLS | Terminate TLS at load balancer / ingress |
| `API_URL` | Public `https://api.example.com` (no localhost) |
| `WEB_URL` | Public web origin for CORS + OAuth redirects |
| OAuth redirects | Register production callback URLs in Google/Azure apps |

### 5.2 Process topology (recommended)

```
                 ┌──────────── load balancer / ingress ────────────┐
                 │                                                 │
                 ▼                                                 ▼
          meet-api × N                                      meet-web (static)
          RUN_WORKERS=false
                 │
                 ├──────── Redis ────────┬───────────────┬─────────────┐
                 │                       ▼               ▼             ▼
                 │              sync_worker      bots_worker   notifications_worker
                 ▼
            Postgres+pgvector
```

### 5.3 Environment groups

**Core:** `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `TOKEN_ENCRYPTION_KEY`, `API_URL`, `WEB_URL`, `NODE_ENV=production`, `RATE_LIMIT_PER_MINUTE`

**Auth / calendar:** `GOOGLE_*`, `MICROSOFT_*`

**AI:** `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `ELEVENLABS_*`

**Bots:** `BOT_*`, `RECALL_*`

**Email:** `EMAIL_ENABLED`, `GMAIL_*`, `POST_MEETING_EMAIL_ATTENDEES`

**Optional S3:** `AWS_*`, `BOT_STORAGE_S3_BUCKET`, `BOT_STORAGE_S3_REGION`

**Slack:** `SLACK_BOT_TOKEN`, `SLACK_SIGNING_SECRET`

### 5.4 OAuth & webhooks

1. Set production `GOOGLE_REDIRECT_URI` / `MICROSOFT_REDIRECT_URI` to `{API_URL}/api/v1/auth/.../callback`.
2. Expose `{API_URL}/api/v1/calendars/webhooks/google|outlook`.
3. After connect: `POST /api/v1/calendars/{id}/watch`.
4. Configure Recall webhook to `{API_URL}/api/v1/bots/webhooks/recall` with `RECALL_WEBHOOK_SECRET`.
5. Slack Request URL: `{API_URL}/api/v1/slack/commands`.

Local push testing: tunnel (ngrok/Cloudflare) → set `API_URL` to the tunnel HTTPS URL.

### 5.5 Security hardening

- Rotate `JWT_SECRET` and encryption keys; restrict DB/Redis network ACLs.
- Disable `POST /auth/dev-login` via `NODE_ENV=production` (or equivalent production flag).
- Edge rate limiting / WAF in front of API.
- Enforce MFA at login when ready (API setup exists; gate is follow-up).
- Monitor `/health/ready` and `/metrics`; wire APM (App Insights, etc.) as needed.

---

## 6. Kubernetes / Terraform blueprints

Repo stubs (not production-complete):

| Path | Purpose |
|------|---------|
| `infrastructure/kubernetes/meet.yaml` | Sample K8s manifests |
| `infrastructure/terraform/main.tf` | Sample cloud resources (e.g. ECR) |
| `infrastructure/monitoring/servicemonitor.yaml` | Prometheus scrape sketch |
| `infrastructure/README.md` | Notes on blueprints |

Treat these as **starting points**. Validate resource requests, secrets, HPA, and network policies before any real cluster deploy.

---

## 7. Database operations

```bash
pnpm db:migrate          # Alembic / ensure schema
pnpm db:seed             # Demo data (non-prod)
```

- Prefer migrations in CI/CD before rolling API.
- Enable **pgvector** on managed Postgres (`CREATE EXTENSION IF NOT EXISTS vector`).
- Backup before schema changes; test restore.

---

## 8. CI/CD (current)

GitHub Actions (partial): FastAPI tests + web build. Extend with:

1. Build/push `meet-api` and `meet-web` images  
2. Run migrations job  
3. Deploy API + workers + web  
4. Smoke: `GET /api/v1/health/ready`

---

## 9. Rollback

1. Redeploy previous API/web image tags.  
2. Avoid irreversible destructive migrations without a down path.  
3. Workers should be compatible with the DB schema of the API version (deploy schema first or use expand/contract).

---

## 10. Troubleshooting

| Symptom | Check |
|---------|-------|
| Ready fails | Postgres/Redis URLs, Compose up, firewall |
| OAuth fails | Redirect URI exact match; `WEB_URL` / `API_URL` |
| Sync stale | Worker running? `RUN_WORKERS`? Redis reachable? |
| Push never fires | Public HTTPS `API_URL`? `/watch` called? |
| Recall stuck | API key, region, webhook secret, public URL |
| RAG empty | `OPENAI_API_KEY`? pgvector extension? reindex note |
| Email silent | `EMAIL_ENABLED`, Gmail creds, Google `gmail.send` scope |

---

## 11. Related documents

- [ARD](./ARD.md) · [TRD](./TRD.md) · [DDD](./DDD.md) · [API Specs](./API_SPEC.md) · [ADRs](./ADR/README.md)
- Root [`README.md`](../README.md) · [`PRODUCT_STATUS.md`](../PRODUCT_STATUS.md)
