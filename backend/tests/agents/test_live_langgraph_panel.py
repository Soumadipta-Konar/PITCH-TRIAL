"""Live 2-turn LangGraph panel smoke test via real Prune/Groq providers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pitchtrial.agents import ArenaOrchestrator, OrchestrationCaps
from pitchtrial.config import Settings
from pitchtrial.engine import FounderProfile
from pitchtrial.evidence import EvidenceStore
from pitchtrial.llm.router import ProviderRouter


def test_live_langgraph_panel_two_turns(tmp_path: Path) -> None:
    cfg = Settings()
    has_prune = bool(cfg.prune_api_key.get_secret_value()) and cfg.budget_prune > 0
    has_groq = bool(cfg.groq_api_key.get_secret_value()) and cfg.budget_groq > 0
    if cfg.pitchtrial_offline_mode or (not has_prune and not has_groq):
        pytest.skip(
            "Live LangGraph panel smoke test skipped (offline mode or no active remote key)."
        )

    root = Path(__file__).resolve().parents[3]
    router = ProviderRouter.from_settings(cfg)
    store = EvidenceStore(sqlite_path=tmp_path / "live_ev.db", enable_qdrant=False)
    orch = ArenaOrchestrator(
        router=router,
        evidence_store=store,
        checkpoint_db_path=tmp_path / "live_cp.db",
        personas_dir=root / "config" / "investors",
        curated_dir=root / "data" / "curated",
        caps=OrchestrationCaps(max_investors_per_turn=2, wall_clock_timeout_s=20.0),
    )
    try:
        orch.start_session(
            session_id="live-panel-smoke",
            founder=FounderProfile(
                startup_name="Aarogya Relay (Fictional)",
                summary="Offline vernacular AI triage assistant for rural Indian clinics.",
                funding_ask_inr=15_000_000,
                equity_offered_bps=800,
            ),
        )
        snap1 = orch.run_founder_turn(
            "live-panel-smoke",
            "Our monthly revenue is ₹5 lakh and we have no competitors in clinic triage.",
            action_kind="pitch",
        )
        investor_msgs = [m for m in snap1["messages"] if m["speaker"] != "founder"]
        assert len(investor_msgs) >= 1
        assert "private_objectives" not in json.dumps(snap1)

        snap2 = orch.run_founder_turn(
            "live-panel-smoke",
            "Actually we earned ₹20 lakh this year total.",
            action_kind="defense",
        )
        assert any(o["severity"] == "critical" for o in snap2["objections"])
    finally:
        orch.close()
        store.close()
