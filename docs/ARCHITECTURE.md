# PitchTrial Architecture

## Repository Layout

- `backend/pitchtrial/engine/` — **Deterministic negotiation core** (pure Python + Pydantic v2; zero LLM, network, or DB imports).
- `backend/pitchtrial/llm/` — OpenAI-compatible provider abstraction, Ollama/Groq/Featherless/Prune adapters, `CreditGuard`, schema validation.
- `backend/pitchtrial/agents/` — LangGraph stateful orchestration, investor policies, bounded routing, cross-talk, private-state isolation.
- `backend/pitchtrial/evidence/` — Document ingestion, local Qdrant + FTS5 hybrid retrieval, claim extraction, deterministic contradiction detection, citation validation.
- `backend/pitchtrial/api/` — FastAPI application factory, security headers, CORS, SSE streaming, session endpoints.
- `frontend/` — Next.js App Router + TypeScript + Tailwind CSS editorial arena UI.
- `config/` — `simulation.yaml` and investor policy configs.
- `scripts/` — Secret scanner, local runner, scripted CLI simulation.

## Security & Isolation Boundaries

1. **Pure Engine Core:** `engine/` accepts typed actions and returns `Result(new_state, events | rejection)` without touching external I/O.
2. **Untrusted Content Separation:** Founder pitch text, uploaded files, and retrieved evidence never mutate rules or state directly; only validated engine actions mutate state.
3. **Private State Isolation:** Investor reservation points, private objectives, and bluff plans remain server-side until post-session debrief reveal.
4. **Single Settings Module:** All environment configuration enters through `pitchtrial.config.Settings` with automatic log redaction.
