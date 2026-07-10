# Meet — Product & Engineering Documentation

Formal documentation for the **built** Meet AI Calendar Assistant (MVP / pilot scale).

| Document | Purpose |
|----------|---------|
| [ARD — Architecture Requirements](./ARD.md) | Business goals, stakeholders, quality attributes, constraints |
| [TRD — Technical Requirements](./TRD.md) | Functional/non-functional requirements mapped to the implementation |
| [DDD — Domain Model](./DDD.md) | Bounded contexts, aggregates, ubiquitous language |
| [Database Design](./DATABASE_DESIGN.md) | Postgres schema, indexes, pgvector, Redis, migrations |
| [API Specs](./API_SPEC.md) | REST / WebSocket / SSE contract summary (`/api/v1`) |
| [ADRs](./ADR/README.md) | Architecture Decision Records |
| [Deployment](./DEPLOYMENT.md) | Local, container, and production deployment guide |

**Live OpenAPI:** `http://localhost:3001/docs` when the API is running.

**Related:** [`../PRODUCT_STATUS.md`](../PRODUCT_STATUS.md) · [`../TODO.md`](../TODO.md) · [`../README.md`](../README.md)
