# PitchTrial Credit Usage & Spend Ledger

**Policy (Section 5.2 & 5.3):**
- Target real-money spend: **\$0.00** unless explicitly approved by the human product owner.
- Default per-provider budget (`BUDGET_<PROVIDER>`): **0** for all metered providers.
- Global kill switch: `PITCHTRIAL_OFFLINE_MODE=true` forces local/offline fallbacks everywhere.
- Never report unmeasured credit usage as exact; record `not measurable` when a provider exposes no usage telemetry.

## Approved Provider Budgets

| Provider | Env Variable | Approved Budget | Status | Notes |
|---|---|---|---|---|
| **Ollama (Local)** | `BUDGET_OLLAMA` | Unlimited (local \$0) | Not installed yet | Local GPU/CPU compute only |
| **Groq** | `BUDGET_GROQ` | 50000 (token cap, free tier) | Active (Free tier, \$0) | Verified live `2026-12-12` (`openai/gpt-oss-20b`) |
| **Featherless AI** | `BUDGET_FEATHERLESS` | 0 | Blocked | Human confirmed no credits yet |
| **Prune Gateway** | `BUDGET_PRUNE` | 50000 (token cap, free tier) | Active (Free tier, \$0) | Verified live `2026-12-12` (`groq/qwen/qwen3.8-27b`) |
| **Gnani.ai** | `BUDGET_GNANI` | 0 | Awaiting key (`HA-006`) | Stage 08 optional voice |
| **Adaption Labs** | `BUDGET_ADAPTION` | 0 | Awaiting key & estimate approval (`HA-007`) | Stage 09 optional fine-tuning |

## Usage Log

| Timestamp (UTC) | Stage | Provider | Purpose | Estimated Units | Actual Units | Cost (USD/INR) | Cumulative Real Spend |
|---|---|---|---|---|---|---|---|
| `2026-12-12T09:37:00Z` | Stage 00 | None | Discovery & public docs verification | 0 | 0 | \$0.00 | \$0.00 |
