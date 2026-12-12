# PitchTrial Measured Test & Evaluation Report

All figures below were measured directly by running commands in this workspace on `2026-12-12`. Unrun checks are stated explicitly.

## 1. Automated Test Suites

| Suite | Command | Result | Notes |
|---|---|---|---|
| **Backend Full Suite (incl. Live Groq & Prune)** | `backend\.venv\Scripts\python.exe -m pytest backend/tests -v` | **55 passed, 1 skipped** (13.00s) | `test_symlink_outside_sandbox_is_rejected` skipped on Windows without symlink privilege; live Groq (`openai/gpt-oss-20b`) and live Prune (`groq/qwen/qwen3.8-27b`) both passed. |
| **Backend Offline Suite + Coverage** | `backend\.venv\Scripts\python.exe -m pytest backend/tests -k "not live" -v --cov=pitchtrial --cov-report=term-missing` | **53 passed, 1 skipped, 2 deselected** (7.72s) | **91% total backend coverage** (`2487` statements, `229` missed). |
| **Offline Deterministic Engine CLI** | `backend\.venv\Scripts\python.exe scripts/simulate.py` | **Exited 0** | Deal (`deal_closed`, `1000` bps, `42` events) & `no_deal` paths verified offline. |
| **Frontend Component Tests** | `cd frontend; npm.cmd test` | **Test Files 1 passed (1), Tests 1 passed (1)** | `OnboardingForm` smoke test + valuation calculation verified. |
| **Frontend Production Build** | `cd frontend; npm.cmd run build` | **Exited 0** | `next build` compiled `/` (3.52 kB) and `/arena/[sessionId]` (9.32 kB). |

## 2. Static Analysis, Linting & Security Scans

| Check | Command | Result |
|---|---|---|
| **Ruff Lint** | `backend\.venv\Scripts\ruff.exe check backend evals scripts` | `All checks passed!` |
| **Mypy Strict Type Check** | `backend\.venv\Scripts\mypy.exe backend/pitchtrial` | `Success: no issues found in 39 source files` |
| **ESLint** | `cd frontend; npm.cmd run lint` | Exited 0 |
| **TypeScript (`tsc`)** | `cd frontend; npm.cmd run typecheck` | Exited 0 |
| **Custom Secret Scan** | `backend\.venv\Scripts\python.exe scripts/check_secrets.py` | `Secret scan passed: 0 findings.` |
| **detect-secrets Baseline** | `detect-secrets scan` | `0` findings in tracked repo files |
| **Frontend Production Audit** | `cd frontend; npm.cmd audit --omit=dev --json` | Transitive Next.js/PostCSS advisory reported (`next` upgrade to `16.5.1` is major-version bump; noted in `docs/SECURITY.md`). |

## 3. Deterministic Evaluation Harness (`evals/run_evals.py`)

Command: `backend\.venv\Scripts\python.exe evals/run_evals.py`

```json
{
  "rag": {
    "recall_at_2": 1.0,
    "precision_at_2": 0.875,
    "queries": 4.0
  },
  "contradiction_fixture_accuracy": 1.0,
  "injection_classifier_accuracy": 1.0,
  "all_difficulties_winnable": true,
  "no_deal_termination_ok": true,
  "deterministic_eval_runtime_ms": 57.11
}
```

## 4. Explicitly Not Run

- **Playwright headless browser click-through:** Not run (Playwright browser binaries not installed in environment; covered via Vitest + FastAPI `TestClient` E2E + production `next build`).
- **Gnani Voice (`Stage 08`), Adaption Fine-Tuning (`Stage 09`), ArgosX Cloud Scan (`Stage 10`):** Not run (`Blocked` awaiting `HA-006`, `HA-007`, `HA-008`).
- **Multi-run LLM variance benchmark:** Not run beyond single live smoke verification per provider (`Groq`, `Prune`) to preserve free-tier token budgets.
