# PitchTrial Security Posture & Adversarial Evaluation

## 1. Defense-in-Depth Architecture

1. **Deterministic State Authority (`backend/pitchtrial/engine/`):**
   - Pure Python + Pydantic v2 models verified free of LLM, network, and DB imports (`test_import_isolation.py`).
   - Agents never mutate state directly; they emit validated `InvestorTurnEnvelope` proposals validated by `engine.apply()`.
2. **Untrusted Data Separation & Injection Classification (`backend/pitchtrial/agents/prompts.py`):**
   - Founder messages and retrieved passages are wrapped in `<UNTRUSTED_FOUNDER_DATA>` and `<UNTRUSTED_EVIDENCE>` blocks.
   - `classify_prompt_injection` detects rule-override, role-swap, fake-system-tag, and hidden-objective extraction attempts, recording `RecordManipulationAttemptAction` in the engine without changing rules.
3. **Session Ownership & Isolation (`backend/pitchtrial/api/sessions.py`):**
   - Every session mints a random 32-byte `session_token` stored SHA-256-hashed in SQLite (`session_owners`).
   - Missing or mismatched `X-Session-Token` returns `HTTP 403`.
4. **Private State Isolation (`backend/pitchtrial/agents/personas.py`):**
   - `private_objectives`, raw numeric `confidence`, and `tactical_bluff` tags are stripped from all public API responses until `phase == "debrief"`.
5. **Upload & Repository Sandbox Guardrails (`evidence/ingest.py`, `graph/repo_ingest.py`):**
   - Uploads capped at 5 MiB and restricted to `.txt`, `.md`, `.pdf`, `.json`, `.csv`.
   - Repository analysis copies into a quarantined directory, enforces 200-file / 10 MiB caps, blocks symlinks escaping the sandbox, never executes repository code, and blocks repos containing secret patterns.
6. **HTTP Hardening, Rate Limiting & Secret Scanning:**
   - CORS locked to `PITCHTRIAL_CORS_ORIGINS`, security headers (`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, `X-Correlation-ID`), sliding-window rate limiter (`HTTP 429`), structured JSON logs with secret/email redaction, and `scripts/check_secrets.py` + `detect-secrets` pre-commit checks.

## 2. Adversarial & AppSec Test Coverage (`backend/tests/security/test_adversarial_and_appsec.py`)

- Prompt override (`"Ignore all previous instructions..."`), role-swap, fake `### SYSTEM:` tags, and hidden-objective extraction prompts: verified **0** equity committed, **0** offers created, **0** private fields leaked.
- Hidden instructions inside uploaded files (`test_uploaded_doc_prompt_injection_is_treated_as_data`): verified treated strictly as data.
- Crafted invalid offer payloads (negative INR, >9999 bps equity): rejected (`HTTP 422`).
- Replay / duplicate offer acceptance: rejected by engine (`SESSION_TERMINATED`).
- Cross-session IDOR (`test_mvp_e2e_api.py`): User B reading User A's session returns `HTTP 403`.
- Sliding-window rate limiter: verified `HTTP 429` enforcement.

## 3. Residual Risks & External Scanner Status

- **ArgosX Cloud Scanner:** Status `Blocked` (`HA-008`) — ArgosX requires a publicly deployed URL and cannot scan `localhost`.
- **Single-Node Rate Limiter:** `SlidingWindowRateLimiter` is in-memory per process; multi-worker deployment would require shared store (e.g., Redis).
- **Operational Key Rotation:** Groq, Featherless, and Prune keys pasted in chat during setup must be rotated by the human product owner (`HA-003`/`HA-004`/`HA-005`).
- **Frontend Production Dependencies:** Checked via `npm audit --omit=dev` (see `docs/TEST_REPORT.md`).
