# ADR-005: Recall.ai for live meeting join

- **Status:** Accepted
- **Date:** 2026-06-01
- **Deciders:** Product / engineering

## Context

Building first-party Zoom/Meet/Teams bots is a large platform effort (compliance, media, reliability). The product needs live join for W1.1 demos and pilots.

## Decision

- Use **Recall.ai** as the live meeting bot provider (`RECALL_API_KEY`, webhook finalize).
- Keep **`BOT_JOINER_MODE=simulated`** for local demos without Recall.
- Mode `auto` selects Recall when the API key is present.
- Persist sessions/transcripts in Meet’s domain model; optional S3 for recordings.

## Consequences

- **Positive:** Fast path to Zoom/Meet/Teams; Meet owns notes/RAG UX.
- **Negative:** Vendor dependency and cost; webhook URL must be public; Zoom-native SDK path not primary.
- **Config:** `RECALL_WEBHOOK_SECRET`, `RECALL_REGION`.
