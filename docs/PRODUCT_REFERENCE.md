# PitchTrial Product Reference (Implemented Behavior)

> **Status:** Foundation initialized (Stage 01). End-to-end negotiation features are added incrementally per stage and recorded here only once implemented and tested.
>
> **Simulation Notice:** All investments, equity, and negotiations in PitchTrial are simulated and do not constitute financial advice.

## Implemented Capabilities

- **Stage 01 Health & Security Baseline:**
  - FastAPI backend (`GET /health`, `GET /ready`) with structured JSON logging, automatic secret/PII redaction, CORS restricted to configured origins, and defensive HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, `X-Correlation-ID`).
  - Central typed configuration (`Settings` via Pydantic Settings).
  - Next.js + Tailwind editorial arena shell displaying a persistent `Simulation` disclaimer banner and live backend health status.
