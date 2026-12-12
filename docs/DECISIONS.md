# PitchTrial Architectural Decisions & Open Contradictions

This document records Architecture Decision Records (ADRs) and open contradictions/ambiguities across source documents.

---

## Open Contradictions & Source Gaps

| ID | Topic | Source A | Source B | Safest Interpretation & Resolution |
|---|---|---|---|---|
| **OC-001** | Missing `02_PitchTrial_Tools_and_Sponsor_Playbook` | Prompt Section 1 expects `docs/source/02_PitchTrial_Tools_and_Sponsor_Playbook` | Workspace root has only `01_PitchTrial_Product_Bible.docx`; `docs/source/` does not exist | Proceed using Prompt Sections 6 & 8 plus official public documentation verified via web search. Mark unverified sponsor claims `Needs human verification`. |
| **OC-002** | Product Bible location | Prompt Section 1 expects `docs/source/01_PitchTrial_Product_Bible` | File is at workspace root `01_PitchTrial_Product_Bible.docx` | Do not delete or move human's file at root without permission. Read directly from root path. |
| **OC-003** | Confidence display vs numeric bounds | Product Bible Section 8.4: founder sees qualitative states (`Skeptical`, `Wavering`, `Leaning in`, `Committed`), not a score out of ten | Prompt Section 6.2: engine tracks `confidence` on 0–100 scale with ±12 per-round bounds and ~60 offer threshold | Keep numeric confidence (0–100) strictly internal to the deterministic engine and server state; expose only qualitative posture labels to the founder during the session, and reveal observable rationales in debrief. |
| **OC-004** | Single-repo vs dual-hackathon rules | Prompt Section 5.4 warns two hackathons share one concept | Both JU Hack Sangram (12h offline window Dec 20) and HackOdisha 6.0 (36h window Dec 11–13) require core prototyping within the event window | Propose explicit repository strategy options in `docs/COMPLIANCE.md`; do not choose on behalf of the human. Tag initial commit truthfully on `2026-12-12`. |
| **OC-005** | Local embedding model on 15.29 GB RAM | Prompt Section 6.1 suggests BGE-M3 (`~2.2 GB` weights) | System has 15.29 GB total RAM (~0.93 GB free at baseline) and 8 GB RTX 4060 VRAM | Use a lightweight local embedding model (`BAAI/bge-small-en-v1.5` via FastEmbed/ONNX or sentence-transformers) as default, behind an embedding interface so BGE-M3 can be swapped if memory permits. |

---

## Architecture Decision Records (ADRs)

### ADR-001: Core Monorepo Stack
- **Date:** 2026-12-12
- **Status:** Accepted
- **Context:** Need a fast, strictly typed, testable full-stack architecture with a pure Python deterministic negotiation engine isolated from LLM/network/DB libraries.
- **Decision:**
  - Backend: Python 3.14 (installed `3.14.3`), FastAPI, Pydantic v2, Pydantic Settings, SQLite (WAL mode).
  - Deterministic core: Pure Python + Pydantic v2 in `backend/pitchtrial/engine/` with zero LLM/network/DB imports.
  - Orchestration: LangGraph with `langgraph-checkpoint-sqlite` (`SqliteSaver` / `AsyncSqliteSaver`).
  - Frontend: Next.js (App Router), TypeScript, Tailwind CSS, Framer Motion (minimal, purposeful, reduced-motion aware).
  - Quality tooling: `pytest`, `hypothesis`, `ruff`, `mypy`/`pyright`, `eslint`, `vitest`, Playwright.
- **Alternatives:** PostgreSQL + Redis + Celery (rejected for MVP complexity and zero-cost local portability).
- **Consequences:** Single-command local startup without requiring Docker daemon to be running. Easy migration path to Postgres later if needed.

### ADR-002: Streaming & Client-Server Transport
- **Date:** 2026-12-12
- **Status:** Accepted
- **Context:** Live multi-investor negotiation updates must stream progressively to the arena UI while founder actions must be reliably validated by the backend engine.
- **Decision:** Use Server-Sent Events (SSE) with event IDs (supporting `Last-Event-ID` resumption) for server-to-client streaming, and standard HTTP `POST` endpoints for founder actions (`start`, `pitch`, `defend`, `evidence`, `offer_action`, `walk_away`). Defer WebSockets unless Stage 08 Gnani realtime voice requires bidirectional audio streaming.
- **Alternatives:** WebSockets for everything (rejected: unnecessary state complexity for text MVP; SSE fits unidirectional turn streaming and reconnects cleanly).
- **Consequences:** Simple stateless HTTP action handlers backed by engine + LangGraph checkpointer; clean SSE reconnect behavior.

### ADR-003: Persistence & Session Isolation
- **Date:** 2026-12-12
- **Status:** Accepted
- **Context:** Sessions must survive server restarts, preserve an immutable append-only event log for replay, and isolate private investor state and multi-user sessions.
- **Decision:** Use SQLite in WAL mode with two complementary layers: (1) an authoritative session + append-only event log table owned by the API/engine persistence layer, and (2) LangGraph's SQLite checkpointer (`langgraph-checkpoint-sqlite`) with `LANGGRAPH_STRICT_MSGPACK=true`. Never store private investor objectives in client-accessible payloads; enforce session ownership tokens/IDs on every API call.
- **Alternatives:** In-memory dict (fails restart requirement), PostgreSQL (overkill for local MVP).
- **Consequences:** Zero external database setup; deterministic event replay verified independently of LLM checkpoints.

### ADR-004: LLM Provider Abstraction & Zero-Cost Default
- **Date:** 2026-12-12
- **Status:** Accepted
- **Context:** Multiple LLM backends (Ollama, Groq, Featherless, Prune gateway) have different availability, rate limits, and credential requirements.
- **Decision:** Build an OpenAI-compatible `LLMProvider` interface in `backend/pitchtrial/llm/` supporting configurable `base_url`, timeouts, bounded retries with jitter, `CreditGuard` tracking, schema-repair retry (max 1), and fallback chains. Support an explicit `PITCHTRIAL_OFFLINE_MODE=true` kill switch and a clearly labeled `# MOCK` rule-based/deterministic fallback when neither Ollama nor API keys are available. Disable semantic caching on all stateful investor turns (`X-Prune-Cache: off` when Prune is active).
- **Alternatives:** Hardcoding a single cloud SDK (violates portability and zero-cost resilience).
- **Consequences:** Development and deterministic tests run at $0 with zero network calls; real providers plug in via `.env` without code changes.

### ADR-005: Retrieval & Local Vector Store Strategy
- **Date:** 2026-12-12
- **Status:** Accepted
- **Context:** Evidence retrieval must work locally with zero paid APIs on a 15.29 GB RAM Windows laptop.
- **Decision:** Use `qdrant-client` in persistent local mode (`QdrantClient(path=...)`) paired with lightweight local embeddings (`BAAI/bge-small-en-v1.5` via `fastembed` or `sentence-transformers`) plus SQLite FTS5 / BM25 lexical search for hybrid retrieval. Provide automatic fallback to pure SQLite FTS5 if Qdrant/embeddings fail to load.
- **Alternatives:** Qdrant Docker container + BGE-M3 (heavier RAM footprint; Docker daemon is currently stopped).
- **Consequences:** Runs inside Python process with low memory overhead; zero external infra required.

### ADR-006: Hackathon Compliance & Repository Strategy
- **Date:** 2026-12-12
- **Status:** Accepted (Human selected **Option A** on `2026-12-12`)
- **Context:** Both JU Hack Sangram (Dec 20, 2026 12-hour offline window) and HackOdisha 6.0 (Dec 11–13, 2026 36-hour window) prohibit submitting pre-finished codebases, while allowing open-source libraries and declared templates.
- **Decision:** **Option A** selected by product owner: maintain this repository (`Pitchtrial`, started `2026-12-12`) as the HackOdisha 6.0 implementation; build a separate clean-room codebase inside the `2026-12-20` 12-hour offline JU Hack Sangram window sharing only product/design docs and permitted open-source dependencies.
- **Alternatives:** Reference prototype only (Option B) or single-event submission (Option C).
- **Consequences:** Full provenance is preserved truthfully; no git history rewriting.


### ADR-007: Defer Neo4j Market Knowledge Graph
- **Date:** 2026-12-12
- **Status:** Accepted
- **Context:** Section 6.6 specifies building a market knowledge graph (and Neo4j Community Edition) only if Stage 05 evidence retrieval leaves a demonstrable multi-hop gap.
- **Decision:** Defer Neo4j Community Edition for the MVP. Stage 05 hybrid retrieval (`EvidenceStore`: SQLite FTS5 + Qdrant local) achieved `Recall@2 = 1.0`, `Precision@2 = 0.875` on curated market & financial fixtures without requiring Docker (which is stopped on the host).
- **Alternatives:** Running Neo4j Community via Docker.
- **Consequences:** Lower RAM/startup footprint and simpler local setup; revisit only when multi-hop investor-to-competitor graph datasets are added post-MVP.
