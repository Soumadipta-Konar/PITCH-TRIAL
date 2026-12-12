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


## Stage 02: Deterministic Negotiation Engine (`backend/pitchtrial/engine/`)

- **Pattern:** Pure immutable `apply(state, action) -> EngineResult(accepted, state, events, rejection)`. Every accepted action produces an append-only `EngineEvent`, and `replay(initial_state, events)` reproduces the exact `SessionState`.
- **Precision:** Monetary values use integer INR (`amount_inr`), equity uses integer basis points (`equity_bps`, `100` bps = `1%`), and implied post-money valuation is derived on demand via integer division `(amount_inr * 10_000) // equity_bps`.
- **Enforced Invariants:**
  - Single-offer equity in `1..9999` bps; total committed equity capped at `max_total_equity_bps` (`4900` bps default).
  - Investor pending exposure + committed capital never exceeds `budget_remaining_inr`.
  - Joint offers validate all-or-nothing across all contributors.
  - Critical open objections block only the owning investor from proposing or improving offers.
  - Confidence increases require validated evidence references or resolved objections and are bounded per round (`±12` default).
  - Absence of evidence yields `inconclusive`, never `contradicted`.
  - Terminal offer statuses (`accepted`, `rejected`, `withdrawn`, `expired`) and terminal session statuses (`deal_closed`, `no_deal`, `abandoned`) are immutable.
  - Seeded PRNG (`seed` + `rng_draws`) makes random draws deterministic across replays.
