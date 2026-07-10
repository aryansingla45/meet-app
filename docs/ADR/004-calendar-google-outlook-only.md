# ADR-004: Google + Outlook only (no CalDAV)

- **Status:** Accepted
- **Date:** 2026-05-01
- **Deciders:** Product

## Context

Supporting CalDAV/Apple Calendar expands sync edge cases (auth, recurrence, push) with limited early-user demand. Google and Outlook cover the target audience.

## Decision

**Do not implement CalDAV.** Calendar providers in product scope: **Google Calendar** and **Microsoft Graph (Outlook / M365)** only, including push webhooks when `API_URL` is public HTTPS.

## Consequences

- **Positive:** Focused sync quality; clearer OAuth story.
- **Negative:** Apple Calendar / generic CalDAV users unsupported.
- **Note:** A `caldav` enum value may exist in schema for historical reasons; it is not a product commitment.
