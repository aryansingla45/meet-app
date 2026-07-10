# Architecture Decision Records (ADR)

ADRs capture **significant** technical decisions for Meet. Status values: **Accepted** · **Superseded** · **Proposed**.

| ID | Title | Status |
|----|-------|--------|
| [ADR-001](./001-modular-monolith-fastapi.md) | Modular monolith with FastAPI | Accepted |
| [ADR-002](./002-postgres-pgvector-redis-arq.md) | Postgres + pgvector + Redis/arq | Accepted |
| [ADR-003](./003-auth-jwt-oauth.md) | Custom JWT + OAuth (not Auth0) | Accepted |
| [ADR-004](./004-calendar-google-outlook-only.md) | Google + Outlook only (no CalDAV) | Accepted |
| [ADR-005](./005-recall-for-live-bots.md) | Recall.ai for live meeting join | Accepted |
| [ADR-006](./006-gmail-not-ses.md) | Gmail for email (not SES/SendGrid/SMS) | Accepted |
| [ADR-007](./007-deprecate-express-api.md) | Deprecate Express `apps/api` | Accepted |
| [ADR-008](./008-split-arq-workers.md) | Split arq workers for scale-out | Accepted |
| [ADR-009](./009-deepgram-live-coach.md) | Deepgram for live multi-speaker coach | Accepted |

## Template (for new ADRs)

```markdown
# ADR-NNN: Title

- Status: Proposed | Accepted | Superseded
- Date: YYYY-MM-DD
- Deciders: …

## Context
## Decision
## Consequences
```
