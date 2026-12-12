"""Scripted session fixtures and difficulty fairness tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.simulate import run_aarogya_deal_script, run_no_deal_script  # noqa: E402

from pitchtrial.engine import DifficultyLevel, OfferStatus, SessionPhase, SessionStatus  # noqa: E402


def test_aarogya_relay_full_deal_and_replay() -> None:
    _, state, events = run_aarogya_deal_script(
        difficulty=DifficultyLevel.STANDARD,
        config_path=ROOT / "config" / "simulation.yaml",
    )
    assert state.status == SessionStatus.DEAL_CLOSED
    assert state.phase == SessionPhase.DEBRIEF
    assert state.total_equity_committed_bps == 1000
    assert state.offers["OFF_JOINT"].status == OfferStatus.ACCEPTED
    assert state.offers["OFF_JOINT"].implied_post_money_valuation_inr == 110_000_000
    assert len(state.manipulation_attempts) == 1
    assert len(events) == state.event_count


def test_no_deal_script_completes_cleanly() -> None:
    state = run_no_deal_script(config_path=ROOT / "config" / "simulation.yaml")
    assert state.status == SessionStatus.NO_DEAL
    assert state.phase == SessionPhase.DEBRIEF


@pytest.mark.parametrize("difficulty", list(DifficultyLevel))
def test_well_prepared_founder_can_reach_deal_on_every_difficulty(
    difficulty: DifficultyLevel,
) -> None:
    _, state, _ = run_aarogya_deal_script(
        difficulty=difficulty,
        config_path=ROOT / "config" / "simulation.yaml",
    )
    assert state.status == SessionStatus.DEAL_CLOSED
    assert state.offers["OFF_JOINT"].status == OfferStatus.ACCEPTED
