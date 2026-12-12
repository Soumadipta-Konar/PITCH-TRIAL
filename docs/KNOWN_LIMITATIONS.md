# PitchTrial Known Limitations & Future Work

1. **Voice Integration (`Stage 08 — Blocked`, `HA-006`):** Gnani.ai STT/TTS requires human credentials and explicit consent; text-only experience is 100% complete and tested, and `ENABLE_VOICE_GNANI` remains `false`.
2. **Model Specialization (`Stage 09 — Blocked`, `HA-007`):** Adaption Labs fine-tuning requires account/credit approval and deployment feasibility verification; baseline Groq/Prune/Ollama models sit cleanly behind `ProviderRouter`.
3. **ArgosX Cloud Scan (`Stage 10 — Blocked`, `HA-008`):** Requires public deployment approval; local adversarial/AppSec suites and secret scans pass.
4. **Local Ollama Model Pull (`HA-002`):** Ollama CLI is installed locally, with 0 models pulled yet (`ollama list`). Until `ollama pull` completes, local fallback uses deterministic `# MOCK` mode when `PITCHTRIAL_OFFLINE_MODE=true`.
5. **Featherless AI (`HA-004`):** Key provided has no active credits yet (`BUDGET_FEATHERLESS=0`); blocked by `CreditGuard`.
6. **Embeddings & Market Graph (`ADR-005` / `ADR-007`):** Evidence retrieval uses hybrid SQLite FTS5 + Qdrant local feature-hashed embeddings (`Recall@2=1.0, Precision@2=0.875` on curated fixtures) rather than `BGE-M3` (~2.2 GB) or Neo4j Community Edition (Docker daemon stopped).
7. **Browser Playwright E2E:** Frontend component tests (`vitest`), `eslint`, `tsc --noEmit`, and production `next build` all pass; full headless Playwright browser click-through was not run because Playwright browser binaries are not installed in this environment.
8. **Windows Symlink Test:** `test_symlink_outside_sandbox_is_rejected` skipped on Windows without Developer Mode/elevation; path-traversal & quarantine checks ran on all files.
9. **Playbook & Hackathon Official Rules (`OC-001`, `HA-001`):** `02_PitchTrial_Tools_and_Sponsor_Playbook` was absent from workspace, and official JU Hack Sangram / HackOdisha 6.0 rule files remain `Needs human verification`.
