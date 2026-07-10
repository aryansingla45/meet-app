# ADR-002: Postgres + pgvector + Redis/arq (not Kafka/Pinecone)

- **Status:** Accepted
- **Date:** 2026-03-15
- **Deciders:** Product / engineering

## Context

Enterprise design called for Kafka, Elasticsearch, and Pinecone. MVP needs durable storage, background jobs, and RAG without operating five data systems.

## Decision

- **PostgreSQL 15** as system of record (SQLAlchemy + Alembic).
- **pgvector** for embeddings; **JSON embedding fallback** if the extension is unavailable.
- **Redis** for cache, rate limits, OAuth state, SSE pub/sub, and **arq** job queue.
- Defer Kafka / Pinecone until scale or product requirements demand them.

## Consequences

- **Positive:** Compose-friendly; RAG co-located with notes; fewer moving parts.
- **Negative:** Not 100K syncs/sec; Redis/arq is not a durable enterprise bus; vector ops limited by Postgres sizing.
- **Operator note:** Managed Postgres + Redis HA is required before serious production traffic.
