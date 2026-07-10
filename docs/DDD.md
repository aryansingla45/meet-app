# Domain-Driven Design (DDD) — Meet

**Version:** 1.0 (as-built modular monolith)  
**Date:** 2026-07-10

This document describes the **ubiquitous language**, **bounded contexts**, and **aggregates** reflected in `backend/app/`. Contexts share one Postgres database and one FastAPI process; boundaries are logical (packages/services), not separate deployables.

---

## 1. Ubiquitous language

| Term | Meaning |
|------|---------|
| **User** | Account holder; owns calendars, prefs, notes, bot sessions |
| **Calendar** | Connected Google or Outlook calendar with encrypted OAuth tokens |
| **Event** | Timed calendar item; may be AI-created or focus block; may have RRULE |
| **Scheduling preferences** | Work hours, gaps, DND, lunch, max meetings/day, travel buffer |
| **Meeting request** | Natural-language ask + parsed intent + status toward confirmation |
| **Proposed slot** | Candidate start/end respecting prefs and conflicts |
| **Conflict** | Overlap with existing events (including expanded recurrence) |
| **Free/busy** | Busy intervals for one or more attendee emails |
| **Bot session** | Lifecycle of a meeting bot for a URL (scheduled → joining → done) |
| **Fleet node** | Logical capacity unit for bot placement (MVP bookkeeping) |
| **Transcript / segment** | Full text and timed speaker turns from a session |
| **Meeting note** | Durable summary/content linked to user (and optionally event) |
| **Knowledge chunk** | Embedded fragment of a note for RAG retrieval |
| **Notification** | In-app alert; may be pushed over SSE |
| **Conversation route** | Classification of NL input to scheduling, notes, or other intents |
| **Idempotency key** | Client key preventing duplicate mutating side effects |

---

## 2. Bounded contexts

```
┌──────────────── Identity ────────────────┐
│ User, MFA prefs, GDPR export/delete      │
└───────────────────┬──────────────────────┘
                    │ owns
┌───────────────────▼──────────────────────┐
│ Calendar Sync                            │
│ Calendar, Event, EventAttendee, watches  │
└───────────────────┬──────────────────────┘
                    │ feeds
┌───────────────────▼──────────────────────┐
│ Scheduling                               │
│ MeetingRequest, SchedulingPreferences,   │
│ propose / freebusy / confirm             │
└──────────────────────────────────────────┘

┌──────────────── Meeting Capture ─────────┐
│ BotFleetNode, BotSession, Recording,     │
│ Transcript, Segments → MeetingNote       │
└───────────────────┬──────────────────────┘
                    │ indexes
┌───────────────────▼──────────────────────┐
│ Knowledge (RAG)                          │
│ MeetingNote, KnowledgeChunk, ask/search  │
└──────────────────────────────────────────┘

┌──────────────── Channels ────────────────┐
│ Voice STT/TTS, Slack, ConversationRouter │
│ Notifications, Analytics / Digest        │
└──────────────────────────────────────────┘
```

| Context | Primary code | External systems |
|---------|--------------|------------------|
| **Identity** | `endpoints/auth.py`, `endpoints/users.py` | Google/MS OAuth |
| **Calendar Sync** | `endpoints/calendars.py`, `endpoints/events.py`, sync workers | Google Calendar, Graph |
| **Scheduling** | `endpoints/scheduling.py`, NLU services | Anthropic |
| **Meeting Capture** | `endpoints/bots.py`, bot_manager / joiner | Recall.ai, optional S3 |
| **Knowledge** | `endpoints/notes.py`, embedding/RAG services | OpenAI, pgvector |
| **Channels** | voice*, slack, conversation, notifications, analytics | Slack, Whisper, ElevenLabs, Gmail |

### Context map (relationships)

| Upstream | Downstream | Integration style |
|----------|------------|-------------------|
| Identity | All | Shared `User` aggregate root ID |
| Calendar Sync | Scheduling | Read events for conflicts / freebusy |
| Scheduling | Calendar Sync | Confirm writes Event (+ provider create) |
| Meeting Capture | Knowledge | Creates/indexes MeetingNote |
| Knowledge | Channels | Ask used by Slack `/ask`, voice, bots ask |
| Channels | Scheduling / Knowledge | Conversation router dispatches |

---

## 3. Aggregates & entities

### 3.1 Identity

**Aggregate root: `User`**
- Entities/value: email, password_hash?, timezone, preferences_json, subscription_tier, org_id?
- Related: `SchedulingPreferences` (1:1), calendars, notes, notifications, bot sessions

**Invariants**
- Email unique.
- Password required for email/password accounts (OAuth-only users may omit hash).

### 3.2 Calendar Sync

**Aggregate root: `Calendar`**
- Encrypted tokens, provider, sync_state, webhook channel metadata
- Children: `Event` (+ `EventAttendee`)

**Invariants**
- Provider ∈ {google, outlook} for supported product paths (caldav enum may exist but unused).
- Sync jobs are per-calendar; tokens refreshed via provider SDKs.

### 3.3 Scheduling

**Aggregate root: `MeetingRequest`**
- request_text, parsed_intent, status, created_event_id?, processing_time_ms

**`SchedulingPreferences`** (owned by User)
- Gaps, max/day, DND windows, lunch, focus defaults

**Domain services (not entities)**
- Parse intent (LLM)
- Conflict checker (RRULE-aware)
- Slot proposer
- Free/busy aggregator

### 3.4 Meeting Capture

**Aggregate root: `BotSession`**
- platform, meeting_url, status, metadata_json (e.g. recallBotId)
- Optional: `BotRecording` (1:1), `BotTranscript` (1:1) → segments
- Links: user, optional event, optional meeting_note, optional fleet_node

**`BotFleetNode`**
- Capacity bookkeeping for placement

**Invariants**
- Terminal statuses finalize transcript/note pipeline once.
- Live join requires Recall when mode ≠ simulated.

### 3.5 Knowledge

**Aggregate root: `MeetingNote`**
- title, content, transcript?, source, event_id?
- Children: `KnowledgeChunk` (content, metadata_json, embedding)

**Domain services**
- Chunker, embedder, retriever, answer synthesizer (citations)

### 3.6 Channels & ops

| Entity | Role |
|--------|------|
| `Notification` | User-visible alert |
| `ConversationSession` | Optional multi-turn context |
| `AuditLog` | Security/ops trail |
| `IdempotencyKey` | Dedup mutating HTTP |

---

## 4. Domain events (logical)

Not a Kafka event bus today; these are **logical** outcomes often followed by Redis enqueue or SSE publish:

| Event | Typical reaction |
|-------|------------------|
| `CalendarConnected` | Initial sync job |
| `CalendarPushReceived` | Enqueue `sync_calendar` |
| `MeetingRequestConfirmed` | Create Event; notify |
| `BotSessionCompleted` | Persist transcript; create note; embed; email; notify |
| `NoteIndexed` | Chunks searchable |
| `NotificationCreated` | SSE publish to user channel |
| `WebhookExpiring` | `renew_webhooks` cron |

---

## 5. Anti-corruption layers

| External | ACL / adapter location | Translates to |
|----------|------------------------|---------------|
| Google Calendar API | Google sync service | `Calendar` / `Event` |
| Microsoft Graph | Outlook sync service | `Calendar` / `Event` |
| Recall.ai | bot_joiner + webhook handler | `BotSession` + transcript |
| Anthropic | scheduling NLU | `parsed_intent` on `MeetingRequest` |
| OpenAI Whisper / embeddings | voice + RAG services | text / vectors |
| Slack payloads | slack endpoint | conversation router intents |
| Gmail | email service | outbound notes/digest |

---

## 6. Strategic design notes

1. **Modular monolith:** One deployable API keeps transactional consistency (e.g. note + chunks) simple; workers scale independently for I/O-heavy jobs.
2. **Shared kernel:** `User.id` and time/timezone conventions are shared across contexts.
3. **No CalDAV context:** Explicitly excluded; do not expand Calendar provider without a new ADR.
4. **RAG in-DB:** Knowledge stays in Postgres/pgvector to avoid a second system of record for MVP.
5. **Future extraction:** Meeting Capture and Calendar Sync are the first candidates for separate services if queue depth or blast radius demands it (would need an ADR).

---

## 7. Model reference (ORM)

Canonical definitions: `backend/app/db/models/__init__.py`.

Enums of note: `CalendarProvider`, `MeetingRequestStatus`, `MeetingPlatform`, `BotSessionStatus`, `SubscriptionTier`, `AttendeeResponseStatus`.
