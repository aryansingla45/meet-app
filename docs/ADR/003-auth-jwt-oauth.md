# ADR-003: Custom JWT + OAuth (not Auth0 / full SSO)

- **Status:** Accepted
- **Date:** 2026-04-01
- **Deciders:** Product / engineering

## Context

Users need email/password and Google/Microsoft login. Full Auth0/OIDC enterprise SSO was out of MVP budget/complexity.

## Decision

- Issue **JWT** access + refresh tokens; web uses **HttpOnly cookies** (`meet_access`, `meet_refresh`); mobile/API may use **Bearer**.
- Support **email/password** (bcrypt) and **Google/Microsoft OAuth**.
- Encrypt provider tokens at rest with **AES-GCM** (`TOKEN_ENCRYPTION_KEY`).
- Provide **TOTP MFA setup** APIs; login enforcement deferred.
- GDPR **export** and **delete** endpoints on the user.

## Consequences

- **Positive:** Full control; works offline/dev; no Auth0 dependency.
- **Negative:** Security hardening (rotation audits, MFA gate, WAF) is on the product team; not enterprise IdP-ready.
- **Risk:** MFA not enforced at login until a follow-up change.
