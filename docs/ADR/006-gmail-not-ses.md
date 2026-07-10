# ADR-006: Gmail for transactional email (not SES/SendGrid/SMS)

- **Status:** Accepted
- **Date:** 2026-06-15
- **Deciders:** Product

## Context

Post-meeting notes and weekly digests need email. Introducing SES/SendGrid/SMS adds vendors and compliance surface the product owner declined.

## Decision

Send email **only via Gmail**:

1. Preferred: user Google OAuth with `gmail.send`
2. Fallback: Gmail app password SMTP (`GMAIL_SENDER_EMAIL` + `GMAIL_APP_PASSWORD`)
3. Optional: dedicated mailbox refresh token (`GMAIL_REFRESH_TOKEN`)

**No** SendGrid, SES, or SMS in scope.

## Consequences

- **Positive:** Aligns with Google-centric users; simple env setup.
- **Negative:** Deliverability/rate limits of Gmail; not ideal for high-volume SaaS blast; SMS unreachable.
- **Flag:** `EMAIL_ENABLED`, `POST_MEETING_EMAIL_ATTENDEES`.
