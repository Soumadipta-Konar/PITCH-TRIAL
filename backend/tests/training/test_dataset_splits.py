"""Tests for Stage 09 dataset splits, leak prevention, and Adaption CreditGuard."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from training.adaption_client import AdaptionClient  # noqa: E402
from training.dataset import (  # noqa: E402
    TrainingExample,
    build_splits,
    export_jsonl_splits,
    verify_no_leakage,
)
from training.eval_baseline import run_baseline_eval  # noqa: E402

from pitchtrial.llm.guard import BudgetExceededError, CreditGuard  # noqa: E402


def test_train_eval_splits_have_zero_leakage(tmp_path: Path) -> None:
    train, eval_set = build_splits()
    assert len(train) >= 6
    assert len(eval_set) >= 6
    assert all(ex.synthetic for ex in train + eval_set)

    # Leakage check must catch duplicate prompt across train & eval
    leaked = TrainingExample(
        id="LEAK",
        category=train[0].category,
        investor_id=train[0].investor_id,
        prompt=train[0].prompt,
        expected_action_type=train[0].expected_action_type,
        expected_tactical_bluff=train[0].expected_tactical_bluff,
    )
    with pytest.raises(ValueError, match="leakage"):
        verify_no_leakage(train, [leaked])

    t_path, e_path = export_jsonl_splits(tmp_path)
    assert t_path.exists() and e_path.exists()


def test_adaption_blocks_when_budget_zero_and_baseline_eval_runs() -> None:
    guard = CreditGuard(offline_mode=False, budgets={"adaption": 0})
    client = AdaptionClient(api_key="dummy-adaption-test-key", guard=guard)
    est = client.estimate_run(dataset_rows=6, epochs=3)
    assert not est.can_execute
    assert est.estimated_units == 21600
    with pytest.raises(BudgetExceededError):
        client.launch_training(dataset_rows=6, epochs=3)

    report = run_baseline_eval(use_live_provider=False)
    assert report["schema_valid_rate"] == 1.0
    assert report["adaption_can_execute"] is False
