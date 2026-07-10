# ADR-007: Deprecate Express `apps/api`

- **Status:** Accepted
- **Date:** 2026-04-15
- **Deciders:** Engineering

## Context

An early Express/Prisma API lived under `apps/api`. The active product backend is FastAPI with SQLAlchemy, matching Python AI/worker tooling.

## Decision

- **FastAPI `backend/`** is the only supported API.
- Treat `apps/api` as **deprecated**; do not add features or document it as the primary backend.
- Clients (web, mobile, Slack) target `http(s)://{host}:3001/api/v1`.

## Consequences

- **Positive:** One source of truth; less dual-maintenance.
- **Negative:** Residual Express Dockerfile/code may confuse newcomers — README must state deprecation clearly.
