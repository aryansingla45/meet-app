# Meet — AI Calendar Assistant

AI-powered calendar assistant from `ENGINEERING_DOCUMENTATION.md`.

## Stack

- **API:** Python FastAPI (`backend/`)
- **Worker:** arq calendar sync (`backend/app/workers`)
- **Web:** React + Vite + TanStack Query/Router + Tailwind (`apps/web`)
- **Mobile:** Expo React Native (`apps/mobile`)
- **DB:** PostgreSQL 15 + SQLAlchemy / Alembic
- **Cache / queue:** Redis
- **Local infra:** Docker Compose (Postgres on `:5433`, Redis on `:6381`)

## Quick start

```bash
# Requires Python 3.12+, Node 20+, Docker, pnpm
pnpm setup
pnpm dev:api    # terminal 1 — FastAPI :3001
pnpm dev:web    # terminal 2 — React :5173
```

- Web: http://localhost:5173
- API health: http://localhost:3001/api/v1/health
- API docs: http://localhost:3001/docs

## Workspace layout

```
backend/        # FastAPI + SQLAlchemy + arq worker
apps/
  web/          # React dashboard
  mobile/       # Expo React Native app
libs/
  shared/       # Shared Zod types (web/mobile)
infrastructure/
  kubernetes/
  terraform/
  monitoring/
scripts/
  setup.mjs
```

## Useful commands

| Command | Description |
|---------|-------------|
| `pnpm setup` | Install JS + Python deps, Docker, migrate, seed |
| `pnpm dev:api` | FastAPI with reload on `:3001` |
| `pnpm dev:web` | Vite web app |
| `pnpm dev:mobile` | Expo mobile |
| `pnpm dev:worker` | arq sync worker |
| `pnpm db:migrate` | Alembic upgrade |
| `pnpm db:seed` | Seed demo user |
| `pnpm test` | Backend pytest |

## Auth

- Google / Microsoft OAuth (set keys in `.env`)
- Dev login: `POST /api/v1/auth/dev-login` (non-production) → `demo@meet.app`
- JWT cookies `meet_access` / `meet_refresh` (web) or Bearer token (mobile)

## Scale-out workers

```bash
RUN_WORKERS=false pnpm dev:api
pnpm dev:worker
```

See [infrastructure/README.md](infrastructure/README.md) and [backend/README.md](backend/README.md).
