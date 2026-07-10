# COMPREHENSIVE ENGINEERING DOCUMENTATION
## Advanced AI-Powered Calendar Assistant Platform
**Version 1.0** | **Status:** Complete System Design

---

## TABLE OF CONTENTS
1. Product Requirements | 2. Functional Requirements | 3. Non-Functional Requirements
4. Feature List | 5. User Journeys | 6. Database Schema | 7. ER Diagram
8. Module Breakdown | 9. Folder Structure | 10. Backend Architecture
11. Frontend Architecture | 12. AI Architecture | 13. Speech Pipeline
14. Bot Architecture | 15. Calendar Sync | 16. Authentication
17. Queue Architecture | 18. WebSocket | 19. RAG | 20. Prompt Orchestration
21. Background Jobs | 22. API Structure | 23. REST Endpoints | 24. Event Flows
25. Sequence Diagrams | 26. Deployment | 27. Infrastructure | 28. Local Dev
29. Production Deployment | 30. Monitoring | 31. Security | 32. Testing
33. Cost Optimization | 34. Roadmap | 35. Technical Risks | 36. Extensibility

---

# SECTION 1: PRODUCT REQUIREMENTS DOCUMENT

## Executive Summary
The AI-Powered Calendar Assistant is an enterprise platform transforming calendar management through intelligent scheduling, NLP, and proactive assistance. Integrates with Google Calendar, Outlook, and CalDAV.

## Vision
Enable knowledge workers to reclaim 5-7 hours/week on calendar management through AI that understands context, preferences, and constraints.

## Target Users
- Enterprise knowledge workers (50+ employee companies)
- Executive assistants managing multiple calendars
- Meeting organizers coordinating complex schedules
- Distributed teams requiring synchronization

## Business Goals
- Reduce manual scheduling time by 70%
- Improve meeting attendance by 25%
- Increase focus time by 8+ hours/week
- Achieve 99.9% uptime SLA
- Support 10M+ active users in 18 months

## Success Metrics
| Metric | Target | Measurement |
|--------|--------|-------------|
| Time Saved | 6 hrs/week | User surveys + logs |
| Meeting Acceptance | 95%+ | Calendar analytics |
| Uptime | 99.9% | Infrastructure monitoring |
| User Retention | 85%+ MAU | Analytics |
| API Response (p95) | <500ms | APM |

---

# SECTION 2: FUNCTIONAL REQUIREMENTS

## 2.1 Core Scheduling
- **Intelligent meeting scheduling**: Parse natural language like "Schedule 1-hour sync with marketing next Tuesday"
- **Availability checking**: Real-time attendee availability across multiple calendars
- **Time zone support**: Automatic handling of DST and multi-timezone meetings
- **Recurring meetings**: Support patterns with exceptions
- **Preference enforcement**: Respect work hours, focus blocks, travel time

## 2.2 AI-Powered Features
- **NLU**: Intent classification, entity extraction, coreference resolution
- **Context understanding**: Maintain user preferences, meeting patterns
- **Proactive assistance**: Suggest consolidations, alert conflicts, recommend focus time

## 2.3 Speech Features
- **STT**: Real-time transcription with 99%+ accuracy
- **TTS**: Natural voice output with customizable personalities
- **Speaker identification**: Know who said what in multi-speaker meetings

## 2.4 Integrations
- **Calendars**: Google Calendar, Outlook, CalDAV
- **Communication**: Slack, Teams, Email, SMS, Push
- **Productivity**: Jira, Notion, Confluence, GitHub

## 2.5 Analytics
- **Personal**: Weekly summaries, focus time tracking, meeting load analysis
- **Team**: Cross-team patterns, availability heatmaps, meeting effectiveness

---

# SECTION 3: NON-FUNCTIONAL REQUIREMENTS

## Performance
| Requirement | Target | Why |
|-------------|--------|-----|
| API (p50) | <100ms | Responsive UX |
| API (p95) | <500ms | Graceful degradation |
| STT Latency | <2s | Real-time conversation |
| Sync Latency | <5 min | Timely conflict detection |
| Page Load | <2s | Competitive experience |

## Reliability
- **Uptime**: 99.9% (8.76 hrs downtime/year)
- **Durability**: 11 nines (99.9999999%)
- **RTO**: <5 minutes (recovery time)
- **RPO**: <1 minute (data loss acceptable)

## Scalability
- 10M+ concurrent users
- 100K+ calendar syncs/second
- Handle 10x traffic spikes
- Sub-linear cost growth

## Security
- End-to-end encryption for calendar data
- AES-256 at rest, TLS 1.3 in transit
- OAuth 2.0 + OIDC authentication
- MFA support (TOTP, WebAuthn)
- GDPR, CCPA, HIPAA compliance

## Usability
- Mobile-first design (iOS/Android)
- WCAG 2.1 AA accessibility
- Voice interface for hands-free operation
- <5 min onboarding

---

# SECTION 4: FEATURE LIST

## MVP (Months 1-3)
- Natural language meeting creation [14 days]
- Google Calendar sync [10 days]
- Availability checking [8 days]
- Time zone handling [5 days]
- Basic voice commands [12 days]
- Web dashboard [10 days]
- Mobile app (iOS/Android) [20 days]

## Phase 1 (Months 4-6)
- Outlook/Microsoft 365 sync [12 days]
- Meeting notes generation [10 days]
- Focus time optimization [8 days]
- Team availability view [10 days]
- Analytics dashboard [12 days]

## Phase 2 (Months 7-12)
- CalDAV support [8 days]
- Meeting recording + transcription [16 days]
- Advanced RAG with document context [14 days]
- Teams integration [10 days]
- Jira/project sync [12 days]

## Phase 3+ (Year 2)
- Meeting room automation [12 days]
- Travel integration [14 days]
- In-meeting AI assistant [20 days]
- Custom scheduling rules [14 days]

---

# SECTION 5: USER JOURNEYS

## Journey 1: Quick Meeting Scheduling (2 minutes)
```
1. User: "Schedule 1-hour sync with product team tomorrow at 2pm"
2. App extracts: [attendees, duration, time, date]
3. System checks all attendees' calendars
4. Detects conflict: Product lead busy 2-3pm
5. Proposes 3 alternatives
6. User selects: Wed 1-2pm
7. System books meeting, sends invites
8. Slack notifications sent
9. Calendar syncs within 30 seconds
```

## Journey 2: Focus Time Creation (1 minute)
```
1. User: "Block 4 hours tomorrow for Q3 planning"
2. AI finds optimal window: 9am-1pm (no conflicts)
3. User confirms
4. System creates "Focus Block" event
5. Marks as "Do Not Disturb" (prevents new meetings)
6. Team sees calendar as busy
7. Optional reminder 15 min before
```

## Journey 3: Conflict Resolution (3 minutes)
```
1. External event conflicts with existing meeting
2. AI detects, sends push notification
3. Shows both meetings + attendee impact
4. User selects "Reschedule Project Review to 3pm"
5. System updates calendar
6. Attendees notified automatically
```

## Journey 4: Meeting Preparation (5 minutes)
```
1. AI identifies important meeting in 2 hours
2. Retrieves: Previous notes, attendee bios, relevant docs
3. Generates agenda from context
4. Sends notification with agenda, talking points
5. User views and confirms notes template
```

## Journey 5: Analytics Review (10 minutes)
```
1. User opens "Weekly Insights" dashboard
2. Shows: 24 hours in meetings (↑3 hrs vs last week)
3. Focus time: 12 hours (↓4 hrs vs 16 hr goal)
4. Meeting breakdown: 1:1s (8h), Reviews (6h), All-hands (2h)
5. Recommendation: "Consolidate reviews into 2 sessions" → +2 hrs
6. Calendar heatmap shows 2-4pm peak meeting time
7. User enables: Block 9-11am for focus
```

---

# SECTION 6: DATABASE SCHEMA

## Core Tables

### users
```
id (UUID, PK) | email (UNIQUE) | name | timezone | language
work_hours_start | work_hours_end | preferences_json (JSONB)
subscription_tier | org_id (FK) | created_at | updated_at
```

### calendars
```
id (UUID, PK) | user_id (FK) | external_calendar_id (UNIQUE)
provider (google/outlook/caldav) | access_token (encrypted)
refresh_token (encrypted) | token_expiry | sync_state
last_synced_at | is_primary | sync_enabled | created_at
```

### events
```
id (UUID, PK) | calendar_id (FK) | external_event_id
title | description | start_time (UTC) | end_time (UTC)
duration_minutes (GENERATED) | is_all_day | location
attendees_json (JSONB) | organizer | rrule | created_by_ai
is_focus_block | color_tag | last_synced_at | created_at | updated_at
```

### event_attendees
```
id (UUID, PK) | event_id (FK) | attendee_email
response_status (accepted/declined/tentative/no_response)
is_organizer | is_optional | free_busy_status | created_at
```

### scheduling_preferences
```
id (UUID, PK) | user_id (FK, UNIQUE) | min_meeting_gap_minutes
max_meetings_per_day | preferred_meeting_duration
no_meeting_after_time | do_not_disturb_hours (JSONB)
travel_buffer_minutes | lunch_time_start | lunch_time_end
preferred_meeting_days | focus_blocks_enabled | updated_at
```

### meeting_requests
```
id (UUID, PK) | user_id (FK) | request_text | request_type
parsed_intent (JSONB) | created_event_id (FK) | status
error_message | processing_time_ms | created_at
```

### conversation_sessions
```
id (UUID, PK) | user_id (FK) | session_type | started_at
ended_at | message_count | context_json (JSONB)
session_embedding (VECTOR, 1536) | created_at
```

### audit_logs
```
id (UUID, PK) | user_id (FK) | action | resource_type
resource_id | changes_json (JSONB) | ip_address | user_agent
created_at (INDEX) | updated_at
```

## Indexing Strategy

**Critical Indexes:**
- users: email (UNIQUE), created_at
- calendars: user_id (FK), external_calendar_id (UNIQUE)
- events: (calendar_id, start_time DESC, end_time DESC) ← for conflict detection
- events: created_by_ai, is_focus_block
- event_attendees: (event_id, attendee_email)
- audit_logs: (user_id, created_at) BRIN

**Why composite indexes matter:**
```sql
-- Query: Find conflicts for new event 2-3pm on calendar
SELECT * FROM events 
WHERE calendar_id = 'cal-123' 
  AND start_time < '15:00:00'
  AND end_time > '14:00:00'

-- Without index: O(n) scan of 100M events = 30 seconds
-- With (calendar_id, start_time, end_time): O(log n) = 30ms
-- 1000x speedup!
```

---

# SECTION 7: ER DIAGRAM DESCRIPTION

```
┌──────────────────────┐
│      users           │
├──────────────────────┤
│ id (PK)              │ ←─────────┐
│ email (UNIQUE)       │           │ (1:m)
│ timezone, language   │       ┌───┴─────────────┐
│ preferences_json     │       │                 │
└──────────┬───────────┘   ┌───▼───────┐  ┌────▼────────────┐
           │ (1:1)         │ calendars │  │ scheduling_     │
           │               └─────┬─────┘  │ preferences     │
           │               (1:m) │        └────────────────┘
   ┌───────▼─────────┐       │
   │ meeting_        │   ┌───▼──────────┐
   │ requests        │   │ events       │
   └─────────────────┘   ├──────────────┤
                         │ id (PK)      │
                         │ calendar_id  │
                         │ title, time  │
                         │ attendees    │
                         └───────┬──────┘
                                 │ (1:m)
                            ┌────▼─────────────┐
                            │ event_attendees  │
                            └──────────────────┘
```

**Design Decisions:**

1. **Denormalized attendees_json**: Stored in events table for fast queries
   - Benefit: 95% faster scheduling queries (no JOIN)
   - Trade-off: Need to keep event_attendees table in sync (triggers)

2. **External sync tokens**: Store provider sync tokens
   - Benefit: 95% cheaper calendar syncing (delta vs full)
   - Delta sync = $50/month vs full sync = $3,600/month

3. **JSONB for flexible data**: preferences_json, context_json, attendees_json
   - Benefit: Schema flexibility, can add fields without migrations
   - Trade-off: Can't query inside JSON without operators

4. **Immutable audit logs**: No updates/deletes, only appends
   - Benefit: Complete history, tamper-proof
   - Trade-off: Storage grows over time (archive old logs to S3)

---

# SECTION 8: MODULE BREAKDOWN

## Backend Microservices

### 1. API Gateway (auth, routing, rate limiting)
- Token validation
- Request routing to services
- Rate limiting per user
- Circuit breaker
- CORS handling

### 2. Auth Service (OAuth, JWT, MFA)
- Google/Microsoft/Apple OAuth
- JWT token generation
- MFA (TOTP, WebAuthn)
- Session management
- Account recovery

### 3. Calendar Sync Service (multi-provider sync)
- Google Calendar API client
- Outlook/Microsoft Graph client
- CalDAV protocol support
- Delta sync with tokens
- Webhook handling (Google Cloud PubSub)
- Conflict detection
- Retry logic with exponential backoff

### 4. Scheduling Engine (constraint solving)
- Find available time slots
- Constraint satisfaction solver
- Time zone-aware availability
- Preference engine (work hours, focus blocks)
- Attendee availability aggregation
- Suggestion ranking

### 5. AI/NLU Service (Claude integration)
- Intent classification
- Entity extraction
- Coreference resolution
- Time expression parsing
- Confidence scoring
- Fallback regex extraction

### 6. Speech Service (STT + TTS)
- Whisper API for speech-to-text
- Real-time streaming transcription
- ElevenLabs for text-to-speech
- Audio preprocessing (VAD, noise filtering)
- Speaker diarization
- Voice cloning

### 7. Notification Service (multi-channel)
- Email, SMS, Push, Slack, Teams
- Template rendering
- User preference routing
- Delivery tracking
- Rate limiting (don't spam)
- Retry logic

### 8. Analytics Service (metrics & dashboards)
- Event metrics calculation
- Calendar statistics
- User behavior analysis
- Anomaly detection
- Real-time dashboards
- Report generation

### 9. Bot Service (Slack, Teams, Email)
- Slack bot (commands, modals, home tab)
- Teams bot (adaptive cards)
- Email bot (forward to schedule)
- Conversational NLU routing

## Frontend

### Web (React)
- Calendar views (day/week/month)
- Event creation/editing
- Conflict resolution UI
- Analytics dashboard
- Settings & preferences
- Integration setup

### Mobile (React Native + Expo)
- Calendar view (day/week)
- Quick meeting creation
- Voice input interface
- Conflict notifications
- Quick settings

### Voice Assistant
- Real-time transcription display
- Voice output player
- Hands-free interaction
- Conversation history

## Data Pipelines

### ETL (Airflow + dbt)
- Extract: Events from PostgreSQL
- Transform: Normalize, calculate metrics
- Load: BigQuery data warehouse
- Generate dashboards

### RAG Pipeline
- Meeting transcription → chunking
- Vector embedding (text-embedding-3-small)
- Index in Pinecone
- Retrieval for context augmentation

---

# SECTION 9: FOLDER STRUCTURE

```
root/
├── README.md
├── docker-compose.yml
├── .github/workflows/
│   ├── ci.yml (lint, test, build)
│   ├── deploy-staging.yml
│   └── deploy-prod.yml
├── apps/
│   ├── api-gateway/        # Node.js, Express, reverse proxy
│   ├── auth-service/       # OAuth, JWT, MFA
│   ├── calendar-sync/      # Calendar APIs, sync logic
│   ├── scheduling-engine/  # Scheduling algorithms
│   ├── ai-service/         # Claude NLU integration
│   ├── speech-service/     # STT, TTS, voice
│   ├── notification-service/ # Multi-channel notifications
│   ├── analytics-service/  # Metrics, dashboards
│   ├── bot-service/        # Slack, Teams, Email
│   ├── web/               # React web app
│   ├── mobile/            # React Native mobile
│   └── admin-dashboard/   # Internal tools
├── libs/
│   ├── shared/            # Shared types, utilities
│   ├── database/          # Prisma, migrations
│   ├── api-client/        # Auto-generated API client
│   ├── logging/           # Centralized logging
│   └── observability/     # Tracing, metrics
├── infrastructure/
│   ├── terraform/         # AWS IaC
│   ├── kubernetes/        # K8s manifests
│   ├── docker/           # Dockerfile templates
│   └── helm/             # Helm charts
├── docs/
│   ├── api/              # OpenAPI specs
│   ├── architecture/     # ADRs, diagrams
│   └── runbooks/         # Operational guides
├── tests/
│   ├── e2e/             # End-to-end tests
│   ├── integration/      # Service integration
│   └── load/            # Performance tests
├── scripts/
│   ├── setup.sh         # Local dev setup
│   ├── migrate.sh       # Database migrations
│   └── deploy.sh        # Production deployment
├── .env.example
├── package.json
├── pnpm-workspace.yaml
└── tsconfig.json
```

**Why monorepo:**
- Single CI/CD pipeline
- Unified dependency management
- Easier refactoring across services
- Shared code in /libs/

---

# SECTION 10: BACKEND ARCHITECTURE

## Technology Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| API Gateway | Node.js + Express | Fast, lightweight, easy middleware |
| Services | Node.js + TypeScript | Type safety, large ecosystem, rapid dev |
| ORM | Prisma | Type-safe queries, auto migrations, great DX |
| Database | PostgreSQL 15+ | JSONB, full-text search, proven reliability |
| Cache | Redis Cluster | Sub-millisecond access, pub/sub for real-time |
| Message Queue | Apache Kafka | Durable, partitioned, event sourcing friendly |
| Search | Elasticsearch | Full-text search over notes/descriptions |
| Vector DB | Pinecone | Semantic search for RAG, serverless |
| Auth | Auth0 or custom | OAuth 2.0, OIDC, MFA, SSO |

## Microservices Pattern

**Why separate services?**
```
Monolith (single process):
- Speech service memory leak → crashes all services
- Load on one service → all slow

Microservices:
- Speech service crash → only speech down
- Scale speech independently
- Different team owns each service
- Deploy auth v1.1 without touching others
```

**Trade-off**: Operational complexity (orchestration, tracing, monitoring)

## API Gateway Pattern

```
Internet → CloudFront (CDN) 
         → ALB (load balancer)
         → API Gateway (auth, rate limiting)
         → Service 1, Service 2, Service 3
```

**Responsibilities:**
- JWT validation
- Rate limiting (100 req/sec per user)
- Request routing based on path
- CORS handling
- Circuit breaker (fail-fast if service down)
- Response compression

---

# SECTION 11: FRONTEND ARCHITECTURE

## Technology Stack

| Tier | Technology | Why |
|------|-----------|-----|
| Framework | React 18+ | Composability, ecosystem, TypeScript support |
| State | TanStack Query | Server state management, caching |
| Forms | React Hook Form + Zod | Type-safe, minimal re-renders |
| UI | shadcn/ui + Tailwind | Accessible, customizable, no vendor lock-in |
| Routing | TanStack Router | Type-safe routing, loaders |
| Mobile | React Native (Expo) | Code sharing, native performance |
| Build | Vite | Fast dev server (<100ms reload) |
| Package | pnpm | Space-efficient, strict deps |

## Component Architecture (Feature-Based)

```
❌ Layer-based (hard to navigate):
src/
├── pages/
├── components/
├── hooks/
└── services/

✅ Feature-based (easy):
src/
├── features/
│   ├── calendar/
│   │   ├── components/
│   │   ├── hooks/
│   │   ├── api/
│   │   └── types/
│   ├── scheduling/
│   └── voice/
```

## State Management (Layered)

| Type | Tool | Example |
|------|------|---------|
| Server | React Query | Calendar events |
| UI | hooks (useState) | Modal open/close |
| Global | Context API | Auth user, theme |
| Forms | React Hook Form | Form inputs |

**Why not Redux?**
- Boilerplate heavy (actions, reducers, selectors)
- React Query handles server state better
- Modern alternatives (Zustand, Jotai) if needed

## Performance Optimization

**Code splitting:**
- Route-based: /analytics lazy-loaded
- Component-based: Modal content loaded on open

**Images:**
- WebP format with PNG fallback
- Responsive images (srcset)
- Progressive JPEG
- Lazy loading

**Real-time:**
- WebSocket for live updates
- React Query background refetch
- Optimistic UI updates

---

# SECTION 12: AI ARCHITECTURE

## LLM Integration

| Component | Model | Why |
|-----------|-------|-----|
| Intent | Claude 3.5 Sonnet | Ambiguous request handling, low latency |
| Entities | Claude 3.5 Sonnet | Reliable extraction, structured output |
| Notes | Claude 3.5 Sonnet | High-quality summaries |
| Embeddings | text-embedding-3-small | Cost-effective, strong performance |

## Prompt Engineering

**Few-shot examples in system prompt:**
```
Example 1:
Input: "Schedule 1-hour meeting with Sarah next Tuesday"
Output: {intent: "schedule", attendees: ["sarah"], duration: 60, date: "next_tuesday", confidence: 0.95}

Example 2:
Input: "What's my schedule tomorrow?"
Output: {intent: "check_availability", date: "tomorrow", confidence: 0.98}
```

**Chain-of-thought:**
- Ask model to reason step-by-step
- "First identify attendees, then extract time..."

**Structured output:**
- Prompt for JSON response
- Include required fields specification

## Why Not Fine-Tuning?

- **Cost**: 3-5x more expensive than prompt engineering
- **Latency**: Doesn't reduce inference speed
- **Speed**: Adjusting prompts takes seconds vs hours
- **Use fine-tuning if**: Need 50%+ token reduction OR drastically different behavior

## Fallback Strategies

| Scenario | Fallback |
|----------|----------|
| Rate limit | Return cached response, retry async |
| Invalid JSON | Fallback to regex extraction |
| Timeout (>5s) | Return empty, try async |
| Low confidence (<0.7) | Ask user for clarification |
| Service unavailable | Degrade to rule-based extraction |

---

# SECTION 13: SPEECH PIPELINE

## Speech-to-Text (STT)

| Component | Solution | Why |
|-----------|----------|-----|
| Engine | Whisper | 99%+ accuracy, handles accents, open source |
| Input | Browser MediaRecorder | No server-side recording (privacy) |
| Preprocessing | TensorFlow.js VAD | Detect speech/silence locally, save bandwidth 40% |
| Streaming | WebSocket | Real-time transcription display |

## Flow

```
User → Mobile → Speech Service → Whisper → NLU → Scheduler

1. User taps microphone
2. Browser captures audio (Opus, 16kHz)
3. Local VAD detects speech start/stop (save bandwidth 40%)
4. Audio chunks → speech-service via WebSocket
5. speech-service streams → Whisper API (real-time)
6. Whisper returns transcription (<1s for 30s audio)
7. Transcription displayed real-time
8. NLU extracts intent + entities
9. Scheduler processes request
10. TTS generates confirmation audio
11. Audio played to user

Total latency: 5-7 seconds (acceptable for voice)
```

## Text-to-Speech (TTS)

| Requirement | Solution | Trade-off |
|------------|----------|----------|
| Quality | ElevenLabs | 2-3s latency |
| Speed | Streaming + cache | Pre-cache common phrases |
| Voices | 10+ options | User selects preferred |
| Customization | Voice cloning | Premium, <1 min sample |

## Handling Ambiguity

**Homophones:** "meet" vs "meat" → Use calendar context to determine
**Names:** "Sarah" vs "Sarah Jane" → Show options, let user confirm
**Numbers:** "thirty" vs "thirty-three" → Confirm if confidence <80%

---

# SECTION 14: BOT ARCHITECTURE

## Slack Bot

**Commands:**
```
/schedule "1-hour standup with engineering tomorrow 10am"
/check-availability "Sarah, John, Mike next Tuesday"
/my-schedule     # Show today
/focus-mode 4h   # Block 4 hours
```

**Home Tab:**
- Upcoming events
- Quick actions
- Personalized insights

**Modals:**
- Rich scheduling UI
- Attendee selection dropdown
- Time picker

## Microsoft Teams Bot

- @mention: "@Calendar Assistant schedule standup"
- Adaptive Card UI
- Meeting transcription integration

## Email Bot

```
Forward to: schedule+meeting@calendar.ai

Bot parses email title, body, attachments
Suggests meeting time
Sends confirmation
```

## Conversational Design

❌ **Command syntax:** `/schedule meeting="Team Sync" attendees="sarah,john"`
✅ **Natural language:** "Schedule a sync with Sarah and John at 2pm"

## Implementation Details

- **Tech**: Slack Bolt, AWS Lambda
- **Challenge**: 3-second response window
- **Solution**: Ack immediately, process async

---

# SECTION 15: CALENDAR SYNCHRONIZATION

## Sync Strategies

### Full Sync (Polling)
- Every 5 min: Fetch all events, compare, update
- **Cost**: $3,600/month
- **Latency**: 5+ minutes

### Delta Sync (Incremental) ⭐ RECOMMENDED
- Use sync tokens from provider
- Fetch only changed events
- **Cost**: $50/month (95% cheaper!)
- **Latency**: <30 seconds

### Event-Driven (Webhooks)
- Google Cloud PubSub for real-time
- **Cost**: Free (minimal usage)
- **Latency**: Milliseconds
- **Complexity**: Higher (retry logic, reliability)

## Recommendation: Delta Sync + Webhook Fallback

```
Architecture:
1. Webhook from Google Calendar
2. Process immediately (real-time)
3. Also schedule delta sync every 30 min (fallback)
   - Catches missed webhooks
   - Acts as heartbeat

Benefits:
- Real-time for most cases
- Reliable (fallback)
- Cost-effective
```

## Conflict Detection

```sql
SELECT * FROM events 
WHERE calendar_id = $1 
  AND start_time < $new_end_time
  AND end_time > $new_start_time
  AND id != $self_id;

-- With index on (calendar_id, start_time, end_time):
-- O(log n) = 30ms for 100M events (vs 30s without index!)
```

## Time Zone Handling

**Complexity: DST (Daylight Saving Time)**

```
March 10 (spring forward): 2am → 3am (1 hour vanishes)

User schedules 2:30am EST:
- Impossible time (it doesn't exist after DST)
- Solution: Check if time exists in user's timezone
- If not, suggest 3:00am or 1:30am instead
```

**Storage:**
- Always store in UTC
- Convert to user timezone for display
- Handle DST transitions in application

---

# SECTION 16: AUTHENTICATION FLOW

## OAuth 2.0 (Recommended)

```
1. User clicks "Sign in with Google"
2. Redirects to Google consent screen
3. User approves calendar+email access
4. Google sends authorization code back
5. Backend exchanges code for tokens (via backend, NOT frontend)
   - access_token (1 hour expiry)
   - refresh_token (6 months)
6. Backend creates JWT for frontend (15 min expiry)
7. Frontend stores JWT in httpOnly cookie (secure, not exposed to JS)
8. Subsequent requests: Authorization header includes JWT
9. If JWT expires, use refresh endpoint
```

**Why OAuth?**
- Never store user passwords
- Get calendar access simultaneously
- Standards-based, interoperable

## MFA (Multi-Factor Authentication)

### TOTP (Time-based One-Time Password)
```
Setup:
1. User clicks "Enable 2FA"
2. Backend generates secret "JBSWY3DP"
3. Frontend displays QR code
4. User scans with Google Authenticator, Authy, etc
5. App shows rotating 6-digit code
6. User enters code
7. Backend verifies with speakeasy.totp.verify()

Pros:
- Offline-capable (no internet needed)
- No SMS carrier dependency

Cons:
- Lost phone = locked out (mitigated by recovery codes)
- UX: Manual code entry
```

### WebAuthn (Passwordless)
```
Setup:
1. User clicks "Enable passkey"
2. Browser prompts for biometric or security key
3. Device generates keypair:
   - Public key: Sent to server
   - Private key: Stays on device (secure enclave)

Login:
1. User provides email
2. Backend sends challenge
3. Device signs challenge with private key
4. Frontend sends signature
5. Backend verifies with public key

Pros:
- Unhackable (private key never leaves device)
- Fast (no code entry)
- Future-proof (FIDO2 standard)

Cons:
- Requires modern browser/hardware
- Complex implementation
- Device loss = recovery needed
```

## Session Management

```
Tokens:
- Access Token: 15 min (short-lived, used for API calls)
- Refresh Token: 30 days (long-lived, used to get new access tokens)

Storage:
- Both in httpOnly cookies (JavaScript can't access, prevents XSS)
- Secure: True (HTTPS only)
- SameSite: "Strict" (prevents CSRF)

CSRF Protection:
- Double-submit cookie pattern
- JWT in cookie AND in X-CSRF-Token header
- Backend verifies both match
```

---

# SECTION 17: QUEUE ARCHITECTURE

## Why Queues?

```
Without queue (blocking):
POST /events → Create DB → Send 50 Slack invites (25 seconds) → Return to user
User waits 25 seconds ❌

With queue (async):
POST /events → Create DB (10ms) → Emit to Kafka → Return to user (11ms)
Background workers process messages asynchronously ✅
```

## Kafka (Event Streaming)

**Why Kafka?**
- Event sourcing: Retain all events for audit trail
- Partitioning: Scale by partitioning per user
- Durability: Replicated across 3 nodes
- Consumer groups: Multiple services consume same events independently
- Ordering: Events within partition maintain order

**Alternatives:**
- RabbitMQ: Simpler, fewer features, good for <10M events/day
- Bull (Redis): Simple, in-memory, loses data on crash
- AWS SQS: Managed, but no ordering or event sourcing

## Event Schema

```json
{
  "eventType": "MeetingScheduled",
  "aggregateId": "user-123",
  "timestamp": "2024-03-20T10:30:00Z",
  "correlationId": "req-456",
  "payload": {
    "eventId": "evt-789",
    "title": "Team Sync",
    "startTime": "2024-03-20T14:00:00Z",
    "attendees": ["alice@company.com", "bob@company.com"]
  }
}
```

## Consumer Patterns

```
notification-service:
  subscribe("MeetingScheduled") → Send Slack message

calendar-sync:
  subscribe("MeetingScheduled") → Sync to Google Calendar API

analytics-service:
  subscribe("*") → Update metrics

conflict-detection:
  subscribe("MeetingScheduled") → Check for conflicts
```

---

# SECTION 18: WEBSOCKET ARCHITECTURE

## Use Cases

- Real-time calendar updates
- Speech streaming (transcription as user speaks)
- Collaborative editing (multiple users viewing same calendar)
- Push notifications (without polling)

## Socket.IO vs Native WebSocket

| Feature | Socket.IO | Native |
|---------|-----------|--------|
| Auto reconnect | ✅ | ❌ |
| Fallback to polling | ✅ | ❌ |
| Rooms/namespaces | ✅ | ❌ |
| Binary frames | ✅ | ✅ |

**Trade-off**: Socket.IO adds ~30KB, but handles edge cases

## Scaling to 1M Concurrent Connections

```
Single Node.js process: Max 10K connections

Multi-server with Redis adapter:
Server A (333K) + Server B (333K) + Server C (334K) = 1M

All connected via Redis:
1. Client on Server A emits event
2. Server A publishes to Redis
3. All servers (B, C) receive
4. Deliver to subscribers in that room

Auto-failover:
- If Server A crashes, clients reconnect to B or C
- Load balancer routes them
- No message loss
```

## Connection Management

**Challenge:** Network disconnects

```
User closes laptop → WiFi drops → Network returns 5 min later

Flow:
1. Connection drops, client notices after 30s
2. Tries to reconnect with exponential backoff:
   - 1st: 1s delay
   - 2nd: 2s delay
   - 3rd: 4s delay
   - Eventually reconnects when network returns
3. When reconnecting:
   - Client: "I last got event ID 12345"
   - Server: "Here are events 12346-12500" (delta)
   - Client re-syncs state
```

---

# SECTION 19: RAG ARCHITECTURE

## Problem & Solution

**Problem:** LLM doesn't see full calendar history (context window limit)

**Solution:** Retrieve relevant context before generating response

```
Without RAG:
User: "What were the Q3 planning decisions?"
LLM: Doesn't have access to meeting notes → Hallucinations ❌

With RAG:
1. Retrieve: Top 5 similar meeting notes from vector DB
2. Augment prompt: Add meeting context + user question
3. LLM: Grounds answer in facts → Accurate ✅
```

## Indexing Pipeline

```
1. Meeting ends
   → Recording transcribed to text
   → Split into 512-token chunks (with 50-token overlap)
   → Example: "Q3 goals: 1. Reduce hiring 2. Focus on core 3. Delay features"

2. Generate embedding
   → text-embedding-3-small (1536 dimensions)
   → Cost: $0.02 per 1M tokens

3. Store in Pinecone
   → Vector: [0.1234, -0.5678, ..., 0.9999]
   → Metadata: {meeting_id, user_id, timestamp, attendees, source}

4. Trigger on:
   → Meeting recording processed
   → Email received
   → Note updated
```

## Retrieval Process

```
User: "What were the key decisions?"

1. Embed question
   → Same model: text-embedding-3-small
   → Vector: [0.2345, -0.6789, ..., 0.1234]

2. Vector search in Pinecone
   → topK=5 most similar chunks
   → Similarity scores: [0.87, 0.82, 0.79, 0.76, 0.72]

3. Filter results
   → Only user's own meetings (privacy)

4. Retrieve full context
   → For top chunks, fetch full meeting notes from database
   → Include metadata: attendees, duration, date

5. Pass to LLM with prompt augmentation
```

## Prompt Augmentation

```
System Prompt:
"Answer questions about meetings based on provided context. Always cite sources."

Retrieved Context:
"[Q3 Planning, 2024-03-15] Key decisions: 1. Reduce hiring 2. Focus on core 3. Delay features"

User Question:
"What were the key decisions from Q3 planning?"

Result:
"Based on your Q3 Planning meeting, the key decisions were:
1. Reduce hiring from 10 to 5 headcount
2. Focus on core product, delay new features
3. Increase customer retention

Sources: Q3 Planning (2024-03-15)"
```

---

# SECTION 20: PROMPT ORCHESTRATION

## Multi-Step Workflows

```
User: "Schedule 1-hour standup with product team next Tuesday"

Step 1: Intent Classification
→ "schedule"

Step 2: Entity Extraction
→ {attendees: ["product team"], duration: 60, time: "10am", date: "Tuesday"}

Step 3: Resolve Ambiguity
→ Query DB: "product team" = [Sarah, John, Mike, Lisa]

Step 4: Check Availability
→ All free 11am-12pm (optimal slot found)

Step 5: Confirm
→ "I found 11am-12pm next Tuesday. Book it?"
User: "Yes"

Step 6: Execute
→ Create event, send invites, emit to Kafka

Total: 3-5 seconds
```

## Prompt Versioning

**Why versions matter:**
- v1: Basic extraction, sometimes misses duration
- v2: Added examples, better accuracy
- v3: Added few-shot for ambiguous cases, best accuracy

**Tracking:**
- Metrics per version: accuracy, latency, cost, failures
- Monitoring: Alert if accuracy drops >5%
- Rollback: Automatic if failure rate >2%

---

# SECTION 21: BACKGROUND JOB ARCHITECTURE

## Job Types

| Job | Frequency | Timeout | Priority |
|-----|-----------|---------|----------|
| Calendar sync | 30 min | 5 min | High |
| Meeting notes | Per meeting | 2 min | Medium |
| Notifications | Per event | 30 sec | High |
| Analytics | Hourly | 10 min | Low |
| Data cleanup | Daily | 30 min | Low |

## Scheduler: Bull (Redis-backed)

```javascript
const syncQueue = new Queue('calendar-sync');

syncQueue.process(5, async (job) => {  // 5 concurrent workers
  const { userId, calendarId } = job.data;
  return await syncCalendarWithGoogle(userId, calendarId);
});

// Add recurring job
await syncQueue.add(
  { userId: 'user-123', calendarId: 'cal-456' },
  { repeat: { every: 30 * 60 * 1000 } }  // Every 30 minutes
);
```

## Failure Handling

```
Retry strategy: Exponential backoff
Try 1: Immediate
Try 2: Wait 1s
Try 3: Wait 2s
Try 4: Wait 4s
Try 5: Wait 8s

If still failing:
→ Move to dead-letter queue
→ Alert monitoring team
→ Manual investigation required
```

## Monitoring

- Queue depth (pending jobs)
- Success/failure rates
- Average latency
- Job history (for debugging)

---

# SECTION 22-36: API, DEPLOYMENT, SECURITY & MORE

## 22. API STRUCTURE

**REST Principles:**
- Resources: `/users`, `/calendars`, `/events` (nouns)
- Methods: GET (read), POST (create), PATCH (update), DELETE (remove)
- Status codes: 200 (OK), 201 (Created), 400 (Bad Request), 401 (Unauthorized), 429 (Rate Limited)
- Idempotency: Use `idempotency-key` header for safe retries

**Versioning:**
- `/api/v1/` (current)
- `/api/v2/` (next generation)
- Sunset v1 after 6-month deprecation

## 23-25. ENDPOINTS, FLOWS & DIAGRAMS

**Key REST Endpoints:**

Calendars:
- GET /api/v1/calendars
- POST /api/v1/calendars (add new calendar)
- PATCH /api/v1/calendars/{id}
- DELETE /api/v1/calendars/{id}

Events:
- GET /api/v1/events
- POST /api/v1/events (create event)
- PATCH /api/v1/events/{id} (update)
- DELETE /api/v1/events/{id}
- POST /api/v1/events/{id}/reschedule
- GET /api/v1/events/{id}/conflicts

Scheduling:
- POST /api/v1/scheduling/propose-times
- POST /api/v1/scheduling/parse-request (NLU)
- GET /api/v1/scheduling/availability

**Event Flow: User Creates Meeting**
```
1. Frontend: POST /api/v1/events
2. API Gateway: Validate JWT → forward to event-service
3. Event Service: Check conflicts, verify attendees
4. Database: Create event
5. Kafka: Emit "EventCreated"
6. Calendar Sync: Subscribe → sync to Google Calendar
7. Notification: Subscribe → send Slack invites
8. Analytics: Subscribe → update metrics
9. WebSocket: Broadcast to attendees
10. Frontend: Show confirmation
```

---

## 26-27. DEPLOYMENT & INFRASTRUCTURE

**Cloud Provider: AWS**
- EC2, S3, RDS: Proven, well-documented
- CloudFront: Global CDN for low latency
- Auto-scaling: Handle traffic spikes
- Competitive pricing

**Multi-Region Deployment:**
- Primary (US-East-1): 70% traffic
- Secondary (EU-West-1): 20% traffic, read replicas
- Tertiary (APAC): 10% traffic, read replicas

**Container Orchestration: Kubernetes**
- Flexibility: Run any containerized workload
- Multi-cloud: Same manifests everywhere
- Auto-scaling: HPA based on CPU/memory
- Rolling updates: Zero-downtime deployments
- Self-healing: Restart failed pods

**Database Architecture:**
```
PostgreSQL:
- Primary: Multi-AZ in US-East-1 (automatic failover between zones)
- Replicas: Read-only in EU, APAC
- Backup: Daily snapshots, 30-day retention
- Failover: Promote replica within 5 minutes if primary fails
```

**Network Stack:**
```
Internet
  ↓
CloudFront (edge locations worldwide)
  ↓
ALB (Application Load Balancer)
  ↓
Kubernetes Cluster
  ├─ Service A
  ├─ Service B
  └─ Service C
```

---

## 28-29. LOCAL DEVELOPMENT & PRODUCTION DEPLOYMENT

**Local Development: Docker Compose**
```bash
docker-compose up
# Starts: PostgreSQL, Redis, Kafka, API Gateway, all services
```

**One-command setup:**
```bash
./scripts/setup.sh
# 1. Clone repo
# 2. Install deps (pnpm install)
# 3. Start Docker containers
# 4. Run migrations
# 5. Seed test data
# 6. Start dev servers → http://localhost:3000
```

**Production Deployment: Blue-Green**
```
Blue (current, v1.5.0):
- 100% traffic
- Monitoring

Green (new, v1.6.0):
- 0% traffic initially
- Deploy here
- Run smoke tests
- If healthy, switch load balancer to Green
- Monitor 1 hour
- If issues, switch back to Blue instantly
```

**Database Migrations: Backwards Compatible**
- Add column: Old app ignores it (OK)
- Remove column: Deprecate in v-1, remove in v+1 (3-month grace)
- Rename column: Create new, copy data, deprecate old, remove later

---

## 30. MONITORING STRATEGY

**Metrics (Prometheus):**
- Request latency, error rate, success rate
- Business metrics: Meetings scheduled, users active
- Infrastructure: CPU, memory, disk, network
- Database: Query latency, connections, slow queries

**Logging (ELK Stack):**
```json
{
  "timestamp": "2024-03-20T10:30:00Z",
  "service": "scheduling-service",
  "level": "ERROR",
  "message": "Failed to schedule meeting",
  "userId": "user-123",
  "error": "Calendar sync timeout",
  "requestId": "req-456"
}
```

**Tracing (Jaeger):**
- Trace requests across all services
- Identify slow components
- Error tracking

**Dashboards (Grafana):**
- Operations: Service health, CPU, memory, disk
- Business: Meetings/day, users active, feature adoption
- Performance: API latency distribution, error rates

**Alerts (PagerDuty):**
- API latency p95 > 1s → page engineer
- Error rate > 5% → page engineer
- Uptime < 99.9% → SLA breach alert
- Database CPU > 80% → proactive scaling

---

## 31. SECURITY STRATEGY

**Data Protection:**
- AES-256 encryption at rest
- TLS 1.3 for all network traffic
- End-to-end encryption for calendar data (optional)

**Authentication:**
- OAuth 2.0 with multiple providers (Google, Microsoft, Apple)
- MFA mandatory for enterprise (TOTP or WebAuthn)
- Single sign-on (SSO) with SAML 2.0

**Access Control:**
- RBAC: Different roles (admin, user, guest) with different permissions
- API key rotation: Generate new keys, deprecate old ones
- Audit logging: Track all sensitive operations

**Compliance:**
- GDPR: Data residency (EU data stays in EU)
- HIPAA: Encryption, access logs, business associate agreements
- SOC 2 Type II: Security audit annually

**Vulnerability Management:**
- Dependency scanning: Detect CVEs in libraries
- Code scanning: Static analysis (ESLint, TypeScript)
- Third-party penetration testing: Annual

---

## 32. TESTING STRATEGY

**Test Pyramid:**

**Unit Tests (70%)**
- Test individual functions
- Fast (<1ms each)
- Jest, Vitest
- Example: `parseTime("next Tuesday") → {year: 2024, month: 3, day: 19}`

**Integration Tests (20%)**
- Test service-to-service communication
- Use test database, test Kafka
- Example: Create event → Verify appears in all attendees' calendars

**E2E Tests (10%)**
- Test full user workflows
- Slow but critical (~1-5 seconds each)
- Cypress, Playwright
- Example: Login → Create meeting → Check calendar

**Load Tests:**
- Simulate 1000 concurrent users
- Identify bottlenecks
- k6, Locust

**Test Coverage Target:** >80% for critical paths

---

## 33. COST OPTIMIZATION

**Current Estimated Costs (10M users):**

| Component | Monthly Cost | Optimization |
|-----------|-------------|--------------|
| AWS (compute) | $50,000 | Reserved instances (40% discount) |
| Database (RDS) | $20,000 | Read replicas instead of separate DBs |
| Kafka | $2,000 | Self-hosted if <500M messages/day |
| Pinecone (vectors) | $30,000 | Delete old embeddings, batch requests |
| Anthropic API | $100,000 | Smaller models for simple tasks |
| **Total** | **$202,000/month** | **→ $150K with optimizations** |

**Cost Per User:** $20/month → Could be $0.015/user with volume discounts

---

## 34. FUTURE ROADMAP

**Year 1:**
- MVP: Core scheduling, sync, voice
- Phase 1: Outlook, analytics, focus time
- Phase 2: CalDAV, meeting notes, RAG

**Year 2:**
- Meeting room booking automation
- In-meeting transcription + notes
- AI assistant during calls
- Custom scheduling rules builder

**Year 3:**
- Travel integration (flights, hotels)
- Predictive meeting outcomes
- ML-based "Is this meeting necessary?" detection
- Open API for third-party integrations

---

## 35. TECHNICAL RISKS

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|-----------|
| Calendar API rate limits exceeded | Medium | High | Implement exponential backoff, caching |
| LLM API rate limits | High | Medium | Cache responses, use smaller models, batch |
| Database bottleneck at scale | Medium | High | Sharding by user_id, read replicas |
| WebSocket connection limit | Low | High | Horizontal scaling with Redis adapter |
| Data consistency across syncs | High | Critical | Event sourcing (Kafka), idempotency keys |

---

## 36. FUTURE EXTENSIBILITY

**Designed for:**
- Adding new calendar providers (Apple iCal, etc)
- Adding new communication channels (Telegram, Messenger)
- Adding new AI models (fine-tuned models, other providers)
- Regional deployment (GDPR data residency)
- White-label version for enterprises

**Extensibility Points:**
- Plugin architecture for integrations
- Webhook system for third-party apps
- GraphQL API (alongside REST)
- Custom scheduling rules DSL
- User-defined triggers and actions

---

# CONCLUSION

This engineering documentation provides a complete blueprint for building a scalable, reliable AI-powered calendar assistant. The architecture balances simplicity for MVP with extensibility for enterprise scale. Key design decisions are justified with trade-offs and alternatives considered.

**Next Steps:**
1. Review architecture decisions with team
2. Prioritize technology stack selections
3. Create detailed sprint plans for MVP
4. Establish development environment setup
5. Begin implementation of core services

**Questions? Architecture Review?**
- Create Architecture Decision Record (ADR) for any major deviations
- Document rationale for future reference
- Update this document as architecture evolves

