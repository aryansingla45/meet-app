# ADR-009: Deepgram for live multi-speaker coach

- **Status:** Accepted
- **Date:** 2026-07-11
- **Deciders:** Product / engineering

## Context

The sales coach overlay must hear **everyone** on a call (multiple speakers), not only the seller’s mic. OpenAI Whisper chunk streaming (`/voice/stream`) lacks low-latency diarization. Building first-party speaker separation is out of MVP scope.

## Decision

Use **Deepgram** live listen (`nova-2` by default) with **`diarize=true`** for the coach path:

- Browser mixes **meeting tab/system audio** (`getDisplayMedia`) + **mic**
- Downsamples to **PCM16 mono 16 kHz**
- Bridges via Meet `WS /api/v1/coach/stream` → Deepgram
- On final client questions → existing **notes RAG** → overlay suggestions

Whisper remains for single-user voice scheduling (`/voice/stream`).

## Consequences

- **Positive:** Real-time multi-speaker labels; fits sales “client asked X” UX.
- **Negative:** New vendor + API key cost; tab-audio capture UX depends on browser permissions.
- **Config:** `DEEPGRAM_API_KEY`, optional `DEEPGRAM_MODEL`.
