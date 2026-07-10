# ADR-008: Split arq workers for scale-out

- **Status:** Accepted
- **Date:** 2026-07-01
- **Deciders:** Engineering

## Context

Calendar sync, long-running bot sessions, and cron digests compete in one worker pool. API processes should not always embed workers (`RUN_WORKERS`).

## Decision

Provide:

| Module | Jobs |
|--------|------|
| `app.workers.sync.WorkerSettings` | All jobs (default) |
| `app.workers.sync_worker.WorkerSettings` | `sync_calendar` |
| `app.workers.bots_worker.WorkerSettings` | `run_bot_session` |
| `app.workers.notifications_worker.WorkerSettings` | `renew_webhooks`, `send_weekly_digests` |

Recommend `RUN_WORKERS=false` on API replicas in pilot/prod, with dedicated worker processes.

## Consequences

- **Positive:** Independent scaling; bot storms do not block calendar sync.
- **Negative:** More processes to supervise; still Redis/arq — not Kafka.
- **Ops:** Operator owns Redis durability and worker autoscaling.
