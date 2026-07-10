# ADR-001: Modular monolith with FastAPI

- **Status:** Accepted
- **Date:** 2026-03-01
- **Deciders:** Product / engineering (Meet MVP)

## Context

The original engineering vision described many microservices, an API gateway, and Kafka. The team needed a shippable product loop (auth → calendar → schedule → bots → notes) with a small team and fast iteration.

## Decision

Implement the backend as a **single FastAPI application** (`backend/`) organized by domain modules (endpoints, services, workers, models). Scale I/O-heavy work with **separate arq worker processes**, not separate HTTP microservices.

## Consequences

- **Positive:** One deployable, shared transactions, simple local DX, OpenAPI for free.
- **Negative:** Blast radius is the whole API; must rely on discipline for module boundaries (see DDD).
- **Follow-up:** Extract Meeting Capture or Calendar Sync only when metrics justify it (new ADR).
