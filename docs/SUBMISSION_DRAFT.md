# Hackathon Submission Draft (NOT SUBMITTED)

> **Status:** Draft prepared for human review only. Nothing has been deployed or submitted publicly.
> **Compliance Strategy:** Option A (`docs/COMPLIANCE.md`) — this codebase was started `2026-12-12` (`v0.0.0-start`) for HackOdisha 6.0; JU Hack Sangram (`2026-12-20`) uses a separate clean-room implementation.

## Project Title
**PitchTrial** — *Don't ask AI for validation. Fight for it.*

## One-Line Summary
An adversarial, stateful, multi-agent startup pitch arena where skeptical AI investors enforce evidence-gated persuasion, catch numeric contradictions, and negotiate under deterministic financial rules.

## Problem
Conventional AI assistants are built to be agreeable, giving founders generic encouragement instead of real due-diligence pressure. First-time founders often meet rigorous financial, technical, and market scrutiny for the first time in a real investor room.

## Solution & Architecture
- **Deterministic Negotiation Core (`backend/pitchtrial/engine/`):** Pure Python + Pydantic v2 state machine using integer INR and basis points (`bps`), enforcing offer caps (`49%` MVP equity limit), investor budgets, critical-objection blocks, round-bounded evidence-gated confidence, and exact event-log replay (`55` passing tests across engine, agents, evidence, API, and security).
- **Stateful LangGraph Panel (`backend/pitchtrial/agents/`):** Persistent SQLite-checkpointed graph orchestrating distinct investor policies (*Financial Skeptic*, *Technical Skeptic*, *Market Detective*, optional *Predatory Negotiator*) with strict server-side private-objective isolation until the post-session debrief.
- **Evidence & Contradiction Engine (`backend/pitchtrial/evidence/`):** Deterministic INR unit normalizer (`lakh`/`crore`/`monthly -> annual`), numeric contradiction detector (`₹5L/mo` vs `₹20L/yr`), strict citation resolver, and session-scoped hybrid SQLite FTS5 + local Qdrant retrieval.
- **Editorial Arena UI (`frontend/`):** Next.js + TypeScript + Tailwind interface with persistent `Simulation` indicators, investor posture cards, live SSE updates, offers/objections/evidence ledger tabs, and an evidence-linked debrief.

## Checklist Before Human Submission
- [ ] Confirm official HackOdisha 6.0 rules in `docs/source/hackathon_rules_hackodisha.md`.
- [ ] Rotate any API keys previously pasted in chat before publishing/deploying.
- [ ] Record live walkthrough video following `docs/DEMO_SCRIPT.md`.
