# Database Design Document (DBDD)

**Product:** Meet — AI Calendar Assistant  
**Version:** 1.0 (as-built)  
**Date:** 2026-07-10  
**Canonical ORM:** `backend/app/db/models/__init__.py`  
**Companion:** [DDD](./DDD.md) · [ADR-002](./ADR/002-postgres-pgvector-redis-arq.md) · [Deployment](./DEPLOYMENT.md)

---

## 1. Purpose

This document describes the **logical and physical** database design for Meet: engines, schemas, tables, keys, indexes, enums, vector storage, Redis (non-relational), migration strategy, and operational notes.

---

## 2. Technology choices

| Store | Role | Local |
|-------|------|-------|
| **PostgreSQL 15** | System of record | Docker `pgvector/pgvector:pg15` on host **:5433** |
| **pgvector** | ANN / cosine distance for RAG | Extension `vector`; column `knowledge_chunks.embedding vector(1536)` |
| **Redis 7** | Ephemeral: arq jobs, rate limits, OAuth state, SSE pub/sub | Host **:6381** |

**ORM:** SQLAlchemy 2.x (async)  
**Migrations:** Alembic (`backend/alembic/`) + `scripts/ensure_schema.py` (`create_all` + column patches)

**Connection (local default):**

```text
postgresql://meet:meet@localhost:5433/meet_app
```

---

## 3. Design principles

1. **UUID primary keys** (`uuid`, generated in app / DB) for all domain tables.
2. **User-centric ownership** — most rows cascade-delete with `users`.
3. **Provider tokens encrypted at application layer** before storage in `calendars.access_token` / `refresh_token` (AES-GCM via `TOKEN_ENCRYPTION_KEY`).
4. **JSONB** for flexible payloads (prefs, intents, metadata, embeddings fallback).
5. **Dual embedding storage** — `embedding_json` (always) + optional `embedding vector(1536)` when pgvector is available.
6. **Timezone-aware timestamps** (`TIMESTAMPTZ`) for event and audit times.
7. **Enums** as PostgreSQL enum types (SQLAlchemy `create_constraint=False` for softer evolution).

---

## 4. Entity-relationship overview

```
users ─┬─< calendars ──< events ─┬─< event_attendees
       │                         ├─< meeting_notes ──< knowledge_chunks
       │                         └─< bot_sessions ─┬─ bot_recordings (1:1)
       │                                           └─ bot_transcripts ──< segments
       ├─ scheduling_preferences (1:1)
       ├─< meeting_requests ──> events (optional)
       ├─< notifications
       ├─< idempotency_keys
       ├─< conversation_sessions
       ├─< audit_logs
       ├─< meeting_notes
       ├─< knowledge_chunks
       └─< bot_sessions ──> bot_fleet_nodes (optional)
```

---

## 5. Enumerations

| Enum type | Values |
|-----------|--------|
| `CalendarProvider` | `google`, `outlook`, `caldav` (*caldav unused in product*) |
| `AttendeeResponseStatus` | `accepted`, `declined`, `tentative`, `no_response` |
| `MeetingRequestStatus` | `pending`, `parsed`, `confirmed`, `completed`, `failed`, `cancelled` |
| `SubscriptionTier` | `free`, `pro`, `enterprise` |
| `MeetingPlatform` | `google_meet`, `zoom`, `teams`, `unknown`, `simulated` |
| `BotSessionStatus` | `queued`, `joining`, `in_meeting`, `recording`, `processing`, `done`, `failed`, `cancelled` |

---

## 6. Table catalog

### 6.1 `users`

| Column | Type | Null | Notes |
|--------|------|------|-------|
| `id` | UUID | PK | |
| `email` | VARCHAR | N | **UNIQUE** |
| `password_hash` | VARCHAR | Y | bcrypt; null for OAuth-only |
| `name` | VARCHAR | Y | |
| `timezone` | VARCHAR | N | default `UTC` |
| `language` | VARCHAR | N | default `en` |
| `work_hours_start` / `work_hours_end` | VARCHAR | N | `HH:MM` strings |
| `preferences_json` | JSONB | N | MFA secret, UI prefs, etc. |
| `subscription_tier` | SubscriptionTier | N | default `free` |
| `org_id` | UUID | Y | future multi-tenant |
| `google_id` | VARCHAR | Y | **UNIQUE** |
| `avatar_url` | VARCHAR | Y | |
| `created_at` / `updated_at` | TIMESTAMPTZ | N | |

**Indexes:** unique on `email`, unique on `google_id`.

---

### 6.2 `calendars`

| Column | Type | Null | Notes |
|--------|------|------|-------|
| `id` | UUID | PK | |
| `user_id` | UUID | N | FK → `users` **ON DELETE CASCADE** |
| `external_calendar_id` | VARCHAR | N | Provider calendar id |
| `provider` | CalendarProvider | N | |
| `access_token` / `refresh_token` | TEXT | Y | **Encrypted at rest (app)** |
| `token_expiry` | TIMESTAMPTZ | Y | |
| `sync_state` | TEXT | Y | Sync token / delta cursor |
| `last_synced_at` | TIMESTAMPTZ | Y | |
| `is_primary` | BOOLEAN | N | |
| `sync_enabled` | BOOLEAN | N | |
| `name` | VARCHAR | Y | |
| `webhook_subscription_id` | VARCHAR | Y | Google/Outlook watch |
| `webhook_resource_id` | VARCHAR | Y | |
| `webhook_expires_at` | TIMESTAMPTZ | Y | Renewed by cron |
| `webhook_client_state` | VARCHAR | Y | Validation token |
| `created_at` / `updated_at` | TIMESTAMPTZ | N | |

**Constraints / indexes**
- `UNIQUE (provider, external_calendar_id)`
- `calendars_user_id_idx` on `user_id`

---

### 6.3 `events`

| Column | Type | Null | Notes |
|--------|------|------|-------|
| `id` | UUID | PK | |
| `calendar_id` | UUID | N | FK → `calendars` **CASCADE** |
| `external_event_id` | VARCHAR | Y | Provider event id |
| `title` | VARCHAR | N | |
| `description` | TEXT | Y | |
| `start_time` / `end_time` | TIMESTAMPTZ | N | |
| `is_all_day` | BOOLEAN | N | |
| `location` | VARCHAR | Y | |
| `attendees_json` | JSONB | N | Denormalized snapshot |
| `organizer` | VARCHAR | Y | |
| `rrule` | VARCHAR | Y | Recurrence rule string |
| `created_by_ai` | BOOLEAN | N | |
| `is_focus_block` | BOOLEAN | N | |
| `color_tag` | VARCHAR | Y | |
| `last_synced_at` | TIMESTAMPTZ | Y | |
| `created_at` / `updated_at` | TIMESTAMPTZ | N | |

**Indexes**
- `events_calendar_time_idx` (`calendar_id`, `start_time`, `end_time`)
- `events_created_by_ai_idx`, `events_is_focus_block_idx`

---

### 6.4 `event_attendees`

| Column | Type | Null | Notes |
|--------|------|------|-------|
| `id` | UUID | PK | |
| `event_id` | UUID | N | FK → `events` **CASCADE** |
| `attendee_email` | VARCHAR | N | |
| `response_status` | AttendeeResponseStatus | N | |
| `is_organizer` / `is_optional` | BOOLEAN | N | |
| `free_busy_status` | VARCHAR | Y | |
| `created_at` | TIMESTAMPTZ | N | |

**Constraints / indexes**
- `UNIQUE (event_id, attendee_email)`
- `event_attendees_event_email_idx`

---

### 6.5 `scheduling_preferences`

One row per user.

| Column | Type | Default / notes |
|--------|------|-----------------|
| `id` | UUID PK | |
| `user_id` | UUID FK **UNIQUE** CASCADE | |
| `min_meeting_gap_minutes` | INT | 15 |
| `max_meetings_per_day` | INT | 8 |
| `preferred_meeting_duration` | INT | 30 |
| `no_meeting_after_time` | VARCHAR | `17:00` |
| `do_not_disturb_hours` | JSONB | list of windows |
| `travel_buffer_minutes` | INT | 0 |
| `lunch_time_start` / `lunch_time_end` | VARCHAR | `12:00`–`13:00` |
| `preferred_meeting_days` | JSONB | `[1..5]` (Mon–Fri) |
| `focus_blocks_enabled` | BOOLEAN | true |
| `updated_at` | TIMESTAMPTZ | |

---

### 6.6 `meeting_requests`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK CASCADE | |
| `request_text` | TEXT | Raw NL |
| `request_type` | VARCHAR | Optional classifier |
| `parsed_intent` | JSONB | LLM/regex output |
| `created_event_id` | UUID FK → `events` **SET NULL** | |
| `status` | MeetingRequestStatus | |
| `error_message` | TEXT | |
| `processing_time_ms` | INT | |
| `created_at` / `updated_at` | TIMESTAMPTZ | |

**Index:** `meeting_requests_user_created_idx` (`user_id`, `created_at`)

---

### 6.7 `conversation_sessions`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK CASCADE | |
| `session_type` | VARCHAR | default `chat` |
| `started_at` / `ended_at` | TIMESTAMPTZ | |
| `message_count` | INT | |
| `context_json` | JSONB | Multi-turn context |
| `created_at` | TIMESTAMPTZ | |

**Index:** `conversation_sessions_user_started_idx`

---

### 6.8 `audit_logs`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK **SET NULL** | Survives user delete |
| `action` | VARCHAR | e.g. login, delete |
| `resource_type` / `resource_id` | VARCHAR | |
| `changes_json` | JSONB | |
| `ip_address` / `user_agent` | VARCHAR | |
| `created_at` | TIMESTAMPTZ | |

**Index:** `audit_logs_user_created_idx`

---

### 6.9 `notifications`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK CASCADE | |
| `type` | VARCHAR | |
| `title` | VARCHAR | |
| `body` | TEXT | |
| `payload_json` | JSONB | Deep links / ids |
| `read_at` | TIMESTAMPTZ | null = unread |
| `created_at` | TIMESTAMPTZ | |

**Indexes:** `notifications_user_created_idx`, `notifications_user_read_idx`

Realtime fan-out uses **Redis pub/sub**, not DB LISTEN/NOTIFY.

---

### 6.10 `idempotency_keys`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK CASCADE | |
| `key` | VARCHAR | Client `Idempotency-Key` |
| `method` / `path` | VARCHAR | Request identity |
| `status_code` | INT | Cached response |
| `response_json` | JSONB | |
| `created_at` | TIMESTAMPTZ | |

**Constraints / indexes**
- `UNIQUE (user_id, key)`
- `idempotency_keys_created_idx` (TTL/cleanup candidate)

---

### 6.11 `meeting_notes`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK CASCADE | |
| `event_id` | UUID FK → `events` **SET NULL** | |
| `title` | VARCHAR | |
| `content` | TEXT | Summary / body |
| `transcript` | TEXT | Optional full transcript |
| `source` | VARCHAR | `manual`, bot, import, … |
| `created_at` / `updated_at` | TIMESTAMPTZ | |

**Index:** `meeting_notes_user_created_idx`

---

### 6.12 `knowledge_chunks`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK CASCADE | Tenant scope for search |
| `meeting_note_id` | UUID FK → `meeting_notes` **CASCADE** | |
| `content` | TEXT | Chunk text |
| `metadata_json` | JSONB | Offsets, speaker, etc. |
| `embedding_json` | JSONB | **Always** stored (OpenAI dims or hash-256) |
| `embedding` | `vector(1536)` | **Optional** physical column (not in ORM; added by `ensure_schema` / RAG) |
| `created_at` | TIMESTAMPTZ | |

**Indexes (ORM):** `knowledge_chunks_user_idx`, `knowledge_chunks_note_idx`  
**Recommended (ops):** IVFFlat / HNSW on `embedding` when volume grows (not created by default MVP).

**RAG query pattern (pgvector):**

```sql
SELECT id, content, 1 - (embedding <=> CAST(:vec AS vector)) AS score
FROM knowledge_chunks
WHERE user_id = :uid AND embedding IS NOT NULL
ORDER BY embedding <=> CAST(:vec AS vector)
LIMIT :lim;
```

Fallback: cosine similarity over `embedding_json` in application code.

**Embedding model:** OpenAI `text-embedding-3-small` (1536 dims) when `OPENAI_API_KEY` set; else deterministic hash-256 vector in JSON only.

---

### 6.13 `bot_fleet_nodes`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `name` | VARCHAR | |
| `platform` | MeetingPlatform | |
| `capacity` / `active_sessions` | INT | Placement bookkeeping |
| `is_online` | BOOLEAN | |
| `metadata_json` | JSONB | |
| `created_at` / `updated_at` | TIMESTAMPTZ | |

---

### 6.14 `bot_sessions`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `user_id` | UUID FK CASCADE | |
| `event_id` | UUID FK **SET NULL** | |
| `fleet_node_id` | UUID FK **SET NULL** | |
| `platform` | MeetingPlatform | |
| `meeting_url` | TEXT | |
| `status` | BotSessionStatus | |
| `error_message` | TEXT | |
| `joined_at` / `left_at` | TIMESTAMPTZ | |
| `meeting_note_id` | UUID FK → `meeting_notes` **SET NULL** | Post-process link |
| `metadata_json` | JSONB | e.g. `recallBotId` |
| `created_at` / `updated_at` | TIMESTAMPTZ | |

**Indexes:** `bot_sessions_user_created_idx`, `bot_sessions_status_idx`

---

### 6.15 `bot_recordings`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `session_id` | UUID FK **UNIQUE** CASCADE | 1:1 |
| `storage_uri` | TEXT | Optional S3 URI |
| `mime_type` | VARCHAR | default `audio/wav` |
| `duration_seconds` / `bytes_size` | INT | |
| `created_at` | TIMESTAMPTZ | |

Binary media is **not** stored in Postgres; only metadata + URI.

---

### 6.16 `bot_transcripts` / `bot_transcript_segments`

**`bot_transcripts`**

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `session_id` | UUID FK **UNIQUE** CASCADE | 1:1 |
| `full_text` | TEXT | |
| `language` | VARCHAR | default `en` |
| `created_at` | TIMESTAMPTZ | |

**`bot_transcript_segments`**

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `transcript_id` | UUID FK CASCADE | |
| `speaker` | VARCHAR | |
| `text` | TEXT | |
| `start_ms` / `end_ms` | INT | |
| `created_at` | TIMESTAMPTZ | |

**Index:** `bot_transcript_segments_transcript_idx`

---

## 7. Referential integrity summary

| Child | Parent | On delete |
|-------|--------|-----------|
| Most user-owned tables | `users` | **CASCADE** |
| `events` | `calendars` | CASCADE |
| `event_attendees` | `events` | CASCADE |
| `knowledge_chunks` | `meeting_notes` | CASCADE |
| `bot_recordings` / `bot_transcripts` | `bot_sessions` | CASCADE |
| `bot_transcript_segments` | `bot_transcripts` | CASCADE |
| `meeting_requests.created_event_id` | `events` | **SET NULL** |
| `meeting_notes.event_id` | `events` | SET NULL |
| `bot_sessions.event_id` / `fleet_node_id` / `meeting_note_id` | respective | SET NULL |
| `audit_logs.user_id` | `users` | SET NULL |

---

## 8. Redis data (non-relational)

Not in Postgres; documented for completeness:

| Use | Pattern |
|-----|---------|
| arq job queue | Redis lists/keys managed by arq |
| Rate limiting | Per-client counters with TTL |
| OAuth state / PKCE | Short-TTL keys |
| Notification SSE | Pub/sub channels per user |

**No Redis persistence requirement for correctness of domain data** — Postgres is SoR. Losing Redis may drop in-flight jobs and live SSE; jobs can be re-enqueued.

---

## 9. Security & privacy

| Concern | Design |
|---------|--------|
| OAuth tokens | Encrypted strings in `calendars.*_token`; key from env |
| Passwords | `password_hash` only (bcrypt); never plaintext |
| MFA | TOTP material in `users.preferences_json` (application-managed) |
| GDPR delete | `DELETE /users/me` cascades user-owned rows; audit may retain anonymized rows |
| GDPR export | Application assembles user-scoped tables |
| Multi-tenant isolation | Queries scoped by `user_id` (no RLS policies in MVP) |

**Future:** PostgreSQL Row Level Security (RLS) if moving to shared-DB multi-tenant with stricter guarantees.

---

## 10. Capacity & indexing guidance (pilot)

| Hot path | Supporting index / note |
|----------|-------------------------|
| Calendar day view | `events_calendar_time_idx` |
| Unread notifications | `notifications_user_read_idx` |
| Bot fleet dashboard | `bot_sessions_status_idx` |
| RAG | User filter + vector distance; add HNSW when chunks ≫ 10k/user |
| Idempotency cleanup | Periodic delete by `created_at` |

**Growth risks:** large `attendees_json` + `event_attendees` duplication; long transcripts in `meeting_notes.transcript` and `bot_transcripts.full_text` — consider object storage for very large blobs later.

---

## 11. Schema lifecycle

| Mechanism | When |
|-----------|------|
| Alembic `alembic/versions/0001_fastapi_baseline.py` | Baseline migration |
| `pnpm db:migrate` / Alembic upgrade | CI and deploys |
| `scripts/ensure_schema.py` | Dev bootstrap: `create_all` + patches (`password_hash`, webhook columns, `vector` extension, `embedding` column) |

**Rule:** Prefer Alembic for production schema changes. `ensure_schema` is a convenience for empty/local DBs and additive patches.

---

## 12. Sample logical DDL (illustrative)

```sql
CREATE EXTENSION IF NOT EXISTS vector;

-- Core identity
CREATE TABLE users (
  id UUID PRIMARY KEY,
  email VARCHAR NOT NULL UNIQUE,
  password_hash VARCHAR,
  -- … see §6.1
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- RAG dual storage
CREATE TABLE knowledge_chunks (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  meeting_note_id UUID REFERENCES meeting_notes(id) ON DELETE CASCADE,
  content TEXT NOT NULL,
  metadata_json JSONB NOT NULL DEFAULT '{}',
  embedding_json JSONB NOT NULL,
  embedding vector(1536),  -- optional physical column
  created_at TIMESTAMPTZ DEFAULT now()
);
```

Authoritative definitions remain in SQLAlchemy models + `ensure_schema.py`.

---

## 13. Out of scope / deferred

| Item | Status |
|------|--------|
| Separate read replicas / CQRS | Not built |
| Kafka / event store tables | Not built |
| Elasticsearch | Not built |
| Pinecone / external vector DB | Deferred (pgvector chosen) |
| Partitioning (`events` by time) | Not required at MVP volume |
| DB-level RLS | Future |

---

## 14. Traceability

| Concern | Document |
|---------|----------|
| Domain meaning of entities | [DDD](./DDD.md) |
| Why Postgres + pgvector + Redis | [ADR-002](./ADR/002-postgres-pgvector-redis-arq.md) |
| API access patterns | [API Specs](./API_SPEC.md) |
| Connection strings & ops | [Deployment](./DEPLOYMENT.md) |
