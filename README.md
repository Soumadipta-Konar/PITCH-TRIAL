<p align="center">
  <img src="assets/hero-banner.svg" width="100%" alt="PitchTrial Animated Hero Banner">
</p>

<p align="center">
  <a href="https://pitch-trail.vercel.app/"><img src="https://readme-typing-svg.demolab.com/?font=JetBrains+Mono&size=15&duration=2800&pause=700&color=E3B555&center=true&vCenter=true&width=900&lines=Don't+ask+AI+for+validation.+Fight+for+it.;4+Skeptical+Investor+Policies%3A+Financial+%C2%B7+Technical+%C2%B7+Market+%C2%B7+Predatory;Deterministic+Core%3A+Integer+INR+%26+Equity+Basis+Points+(Zero+LLM+Math);Evidence-Gated+Persuasion%2C+Contradiction+Detection+%26+Static+AST+Repo+Audit" alt="PitchTrial Animated Typing Tagline"></a>
</p>

<p align="center">
  <a href="https://pitch-trail.vercel.app/"><img src="https://img.shields.io/badge/Live%20App-pitch--trail.vercel.app-0E1116?style=for-the-badge&logo=vercel&logoColor=white" alt="Live App on Vercel"></a>
  <a href="https://pitch-trial.onrender.com/health"><img src="https://img.shields.io/badge/API%20Status-Live%20on%20Render-4A8C6B?style=for-the-badge&logo=render&logoColor=white" alt="FastAPI Backend on Render"></a>
  <a href="https://github.com/Soumadipta-Konar/PITCH-TRIAL/actions/workflows/ci.yml"><img src="https://img.shields.io/badge/CI-Secret%20Scan%20%7C%20Pytest%20%7C%20Vitest-15803D?style=for-the-badge&logo=githubactions&logoColor=white" alt="CI Status"></a>
  <img src="https://img.shields.io/badge/Deal%20Engine-Zero%20LLM%20Math%20(INR%20%26%20BPS)-C99A3B?style=for-the-badge" alt="Deterministic Engine">
  <img src="https://img.shields.io/badge/Orchestration-LangGraph%20%2B%20SQLite%20WAL-141A24?style=for-the-badge" alt="LangGraph">
  <img src="https://img.shields.io/badge/RAG-Qdrant%20%2B%20FTS5%20Hybrid-0284C7?style=for-the-badge" alt="Qdrant + FTS5">
  <img src="https://img.shields.io/badge/Security-ArgosX%20Hardened%20Headers-991B1B?style=for-the-badge" alt="ArgosX Hardened">
  <img src="https://img.shields.io/badge/License-MIT-CA8A04?style=for-the-badge" alt="MIT License">
</p>

<h1 align="center">PitchTrial — Adversarial Investment Arena</h1>
<p align="center">
  A stateful, adversarial multi-agent startup pitch simulation where skeptical AI investors enforce hidden agendas, finite budgets, persistent objections, evidence-gated persuasion, and deterministic deal math.
</p>
<p align="center">
  <b>Live App:</b> <a href="https://pitch-trail.vercel.app/">https://pitch-trail.vercel.app/</a> (Next.js on Vercel) &bull;
  <b>Backend API:</b> <a href="https://pitch-trial.onrender.com/health">https://pitch-trial.onrender.com/health</a> (FastAPI on Render)
</p>

## Launch Video & Live UI Preview

<video src="video/pitchtrial-launch.mp4" width="100%" controls playsinline></video>

> **[Watch / Download PitchTrial Launch Video (`video/pitchtrial-launch.mp4`)](video/pitchtrial-launch.mp4)** — 50-second `1920x1080` walkthrough covering the hook, chatbot sycophancy problem, the 4 skeptical investors, real onboarding & War Room cross-examination, and deterministic deal rules.

<p align="center">
  <img src="video/pitchtrial-youtube-thumbnail.png" width="88%" alt="Introducing PitchTrial — Adversarial Investment Arena">
</p>

---

> [!IMPORTANT]
> **Simulation & Integrity Disclosure:**
> - **Simulation Only — Not Financial Advice:** All funding asks, equity basis points (`bps`), valuations, term sheets, and investor objections in PitchTrial are **simulated**. Every screen carries a visible `Simulation` disclosure.
> - **Fictional Demonstration Data:** Built-in presets such as **`Aarogya Relay (Fictional)`** and benchmark documents in [`data/curated/SOURCES.md`](data/curated/SOURCES.md) are fictional/synthetic fixtures authored strictly for testing and demonstration.
> - **LLM Proposes, Engine Disposes:** LLMs never mutate money, equity, confidence, or deal status directly — every action must pass the pure-Python deterministic core (`backend/pitchtrial/engine/`).

---

## Table of Contents

- [1. Why PitchTrial Exists](#1-why-pitchtrial-exists)
- [2. Meet the Skeptical Investor Panel](#2-meet-the-skeptical-investor-panel)
- [3. System & Multi-Agent Architecture (Mermaid)](#3-system--multi-agent-architecture-mermaid)
- [4. Deterministic Core & Security Architecture](#4-deterministic-core--security-architecture)
- [5. Evidence RAG, Contradiction Detection & Static AST Audit](#5-evidence-rag-contradiction-detection--static-ast-audit)
- [6. Model Integrations, Fine-Tuning & Voice Pipeline](#6-model-integrations-fine-tuning--voice-pipeline)
- [7. Measured Evaluation & Verification Matrix](#7-measured-evaluation--verification-matrix)
- [8. Local Setup & Reproducibility](#8-local-setup--reproducibility)
- [9. API & CI/CD Overview](#9-api--cicd-overview)

---

## 1. Why PitchTrial Exists

Most AI "pitch feedback" tools are polite chatbot wrappers that validate whatever a founder types (`"Great idea! Here's why investors will love it..."`). Real venture pitches fail on unit economics contradictions, unverified traction claims, shallow technical moats, and leverage asymmetry.

| Failure Mode in Generic AI Chatbots | How PitchTrial Enforces Realism |
| :--- | :--- |
| Blindly agrees with unbacked claims | **Evidence-gated confidence:** Confidence cannot increase without verified evidence references or resolved objections, capped per round (`±12` default). |
| Misses cross-turn numeric contradictions | **Deterministic claim normalization:** Catches mismatches such as *"₹5 lakh/month revenue"* (`₹60L` annualized) vs. *"₹20 lakh annual earnings"* before agents respond. |
| Lets the LLM hallucinate deal math | **Pure-Python immutable engine:** Money is integer INR (`int`), equity is integer basis points (`1% = 100 bps`, `49%` MVP cap), and replay reproduces state bit-for-bit. |
| Exposes hidden motives prematurely | **Private-state isolation:** Reservation equity, walk-away triggers, and tactical bluff flags stay server-side until the terminal post-session **Debrief Reveal**. |

---

## 2. Meet the Skeptical Investor Panel

Each panelist loads distinct policy rules (`config/investors/*.yaml`), priority domains, budgets, and walk-away triggers:

| Investor | Role | Policy Focus | Private State Revealed at Debrief |
| :--- | :--- | :--- | :--- |
| **Nandini Rao** (`NR`) | **Financial Skeptic** | Revenue reconciliation, CAC/LTV payback, burn rate, valuation multiples | Max valuation cap, return multiple threshold, contradiction walk-away trigger |
| **Kabir Sen** (`KS`) | **Technical Skeptic** | Architecture depth vs. buzzwords, security boundaries, static repo AST audit | Engineering candor floor, thin-wrapper penalty, novelty rewards |
| **Ishita Bose** (`IB`) | **Market Detective** | Active competitors, switching wedge, signed clinic/customer pilot contracts | Minimum verified pilots required before offering, single-channel penalty |
| **Rohan Malhotra** (`RM`) | **Predatory Negotiator** *(Optional)* | Aggressive equity discounts, leverage probing, `tactical` bluff detection | Target vs. reservation equity `bps`, tactical bluffing behavior |

---

## 3. System & Multi-Agent Architecture (Mermaid)

```mermaid
flowchart LR
  UI["Next.js 15 War Room UI<br/>(Vercel · SSE + POST + Voice)"] -->|X-Session-Token + HTTPS| API["FastAPI Session Gateway<br/>(Render · Rate Limiter + Security Headers)"]
  API --> GRAPH["LangGraph Orchestrator<br/>(SqliteSaver Checkpointer)"]

  subgraph GRAPH_FLOW["Stateful Turn Pipeline"]
    N1["intake_sanitize<br/>(Injection Classifier)"] --> N2["claim_extract<br/>(INR/BPS Normalization)"]
    N2 --> N3["contradiction_check"]
    N3 --> N4["objection_update<br/>(Proactive Evidence Match)"]
    N4 --> N5["route_turn<br/>(Topic & Budget Router)"]
    N5 --> N6["Parallel Investor Nodes<br/>(NR · KS · IB · RM)"]
    N6 --> N7["action_validate &amp; commit_events<br/>(1-Retry Schema + Citation Check)"]
    N7 --> N8["investor_cross_talk<br/>(Bounded ≤ 2)"]
  end

  N7 --> ENGINE["Deterministic Core<br/>backend/pitchtrial/engine/<br/>Zero LLM/Network Imports"]
  N6 --> ROUTER["ProviderRouter + CreditGuard<br/>Adaption -> Prune -> Groq -> Mock"]
  N6 --> RAG["EvidenceStore<br/>SQLite FTS5 + Scoped Qdrant"]
```

---

## 4. Deterministic Core & Security Architecture

- **Pure Engine Isolation (`backend/pitchtrial/engine/`):** Verified by `test_import_isolation.py` to contain zero LLM, network, or database imports. Every mutation follows `apply(state, action) -> Result(new_state, events | rejection)` with append-only deterministic event replay (`scripts/simulate.py`).
- **Hard Deal Invariants (Unit + Hypothesis Property Tests):**
  - Positive integer INR amounts, `1–9,999 bps` per offer, total committed equity capped (`4,900 bps` / `49%` MVP cap).
  - Investor committed + pending exposure never exceeds `budget_remaining`.
  - Critical open objections from investor `X` block `X` from proposing or improving offers.
  - Controlled deception: tactical bluffs on willingness/terms are tagged `tactical_bluff=True` and surfaced in the Debrief, while unsourced factual citations are stripped (`citation_rejected`).
- **Security & ArgosX Hardening:**
  - Frontend HTTP hardening in [`frontend/next.config.ts`](frontend/next.config.ts): `X-Frame-Options: DENY`, `Content-Security-Policy` (including `frame-ancestors 'none'`, explicit backend `connect-src`, `media-src 'self' blob:`), `X-Content-Type-Options: nosniff`, `Permissions-Policy: camera=(), geolocation=(), microphone=(self)`, and `Referrer-Policy: strict-origin-when-cross-origin`.
  - Semantic WCAG landmarks (`<header>` banner + `<main>` regions in `layout.tsx` and `arena/[sessionId]/page.tsx`).
  - SHA-256 hashed per-session `X-Session-Token` ownership verification, injection regression suite (`test_adversarial_and_appsec.py`), redacted JSONL tracing (`logs/traces.jsonl`), and `detect-secrets` + `scripts/check_secrets.py` pre-commit scanning.

---

## 5. Evidence RAG, Contradiction Detection & Static AST Audit

- **Scoped Hybrid Retrieval (`backend/pitchtrial/evidence/`):** Parses `.txt`, `.md`, `.pdf`, `.json`, `.csv` uploads (`<= 5 MiB`), chunks with SHA-256 provenance hashes, and indexes into SQLite FTS5 + local Qdrant filtered strictly by `session_id` + `curated_global`.
- **Span-Verified Citations (`validate_citations`):** Every investor citation must resolve to a stored passage ID in scope and match quoted text; invalid citations are stripped and logged.
- **Static Repository Due Diligence (`backend/pitchtrial/graph/`):** Zero-execution Python `ast` + JS/TS import and route extraction (`StaticAstAnalyzer` behind `GraphifyAdapter`) inside a quarantined audit root, distinguishing confirmed findings from uncertain inferences.

---

## 6. Model Integrations, Fine-Tuning & Voice Pipeline

| Capability | Provider / Stack | Verified Implementation Details |
| :--- | :--- | :--- |
| **Primary Live Inference** | **Adaption Labs** | `deepseek-v4.1-flash-1017` via OpenAI-compatible API under `CreditGuard` (`BUDGET_ADAPTION`) |
| **LoRA Specialization** | **Adaption AutoScientist** | Iterative LoRA runs on `1,024` PitchTrial rows (`Qwen/Qwen3.5-2B` win rate `0.4643` → `Qwen/Qwen3.5-9B` win rate `0.5194`) |
| **AI Gateway Fallback** | **Prune AI Gateway** | `groq/qwen/qwen3.8-27b` with explicit `X-Prune-Cache: off` to prevent stale stateful negotiation responses |
| **Direct LLM Fallback** | **Groq / Ollama / Mock** | `openai/gpt-oss-20b` fallback, local Ollama adapter, and labeled `# MOCK` offline fallback |
| **Voice Pitching (Opt.)** | **Gnani.ai Vachana** | `prisma-v3.0` STT (16 kHz mono WAV browser resampler) + `timbre-v3.0` synthetic investor TTS with zero disk retention |

---

## 7. Measured Evaluation & Verification Matrix

All metrics below were measured by running automated checks in this workspace:

| Suite / Benchmark | Command | Observed Result |
| :--- | :--- | :--- |
| **Backend Offline Suite** | `backend\.venv\Scripts\python.exe -m pytest backend/tests -k "not live"` | **67 passed, 1 skipped, 5 deselected** (`test_symlink_outside_sandbox_is_rejected` skipped on Windows) |
| **Backend Lint & Typecheck** | `ruff check backend evals scripts training` &amp; `mypy backend/pitchtrial` | Clean (`0` errors across 42 source files) |
| **Frontend Suite & Build** | `cd frontend; npm test && npm run lint && npm run typecheck && npm run build` | **5 test files, 15 passed**; ESLint, TypeScript &amp; `next build` exited `0` |
| **Deterministic RAG & Engine Evals** | `backend\.venv\Scripts\python.exe evals/run_evals.py` | `Recall@2=1.0`, `Precision@2=0.875`, `contradiction=1.0`, `injection=1.0`, all difficulties winnable |
| **Stage 09 Live Eval (`Adaption`)** | `backend\.venv\Scripts\python.exe training/eval_baseline.py --live` | `12/12` valid JSON (`schema_valid_rate=1.0`), `exact_action_match=0.5833` (vs `0.0833` mock), `tactical_bluff=1.0` |
| **Secret Scans** | `backend\.venv\Scripts\python.exe scripts/check_secrets.py` &amp; `detect-secrets` | `0` findings |

---

## 8. Local Setup & Reproducibility

### Prerequisites
- Python `3.11+` (tested on `3.14.3`)
- Node.js `20+` and `npm` (tested on `v24.14.1`)
- Git

### Quickstart

```powershell
# 1. Copy environment template (never commit .env)
Copy-Item .env.example .env

# 2. Backend virtual environment & dependencies
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -e "backend[dev]"

# 3. Frontend dependencies
Push-Location frontend
npm.cmd install
Pop-Location

# 4. Start both FastAPI (port 8000) and Next.js (port 3000)
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
```

Or run separately:
- **Backend:** `cd backend; .\.venv\Scripts\uvicorn.exe pitchtrial.api.app:app --reload --port 8000`
- **Frontend:** `cd frontend; npm.cmd run dev`

---

## 9. API & CI/CD Overview

- **Core Session Routes (`backend/pitchtrial/api/sessions.py`):** `GET /health`, `GET /ready`, `GET /api/demo/aarogya-preset`, `POST /api/sessions`, `GET /api/sessions/{id}`, `POST /api/sessions/{id}/turns`, `POST /api/sessions/{id}/evidence`, `POST /api/sessions/{id}/repo-audit`, `GET /api/sessions/{id}/stream` (SSE with `Last-Event-ID`), `POST /api/sessions/{id}/voice/transcribe`, `POST /api/sessions/{id}/voice/synthesize`.
- **CI (`.github/workflows/ci.yml`):** Secret scan, `ruff`, `mypy`, offline `pytest`, `simulate.py`, `evals/run_evals.py`, `eslint`, `tsc`, `vitest`, and `next build`.
- **CD (`.github/workflows/cd.yml`):** Builds backend wheel + frontend bundle with `SHA256SUMS.txt` and gates `deploy-production` behind explicit environment approval.
- **Launch Video Deliverables:** See [`video/README.md`](video/README.md) for HyperFrames re-render instructions (`video/composition/`).

---

*Built under MIT License (`LICENSE`). Music in launch video: "Happy Beats / Business Moves Vol. 12" by Sascha Ende (`ende.app`, CC BY 4.0).*
