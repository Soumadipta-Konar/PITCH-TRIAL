"""Tests for Stage 09 dataset splits, SFT export, leak prevention, and Adaption CreditGuard."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from training.adaption_client import AdaptionClient  # noqa: E402
from training.dataset import (  # noqa: E402
    TrainingExample,
    build_expanded_sft_corpus,
    build_splits,
    export_adaption_raw_jsonl,
    export_jsonl_splits,
    export_sft_jsonl,
    verify_no_leakage,
)
from training.eval_baseline import run_baseline_eval  # noqa: E402

from pitchtrial.llm.guard import BudgetExceededError, CreditGuard  # noqa: E402
from pitchtrial.llm.schemas import InvestorTurnEnvelope  # noqa: E402


def test_train_eval_splits_have_zero_leakage_and_valid_sft_export(tmp_path: Path) -> None:
    train, eval_set = build_splits()
    assert len(train) >= 12
    assert len(eval_set) >= 12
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

    sft_t, sft_e = export_sft_jsonl(tmp_path)
    assert sft_t.exists() and sft_e.exists()
    for line in sft_t.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        assert [m["role"] for m in row["messages"]] == ["system", "user", "assistant"]
        InvestorTurnEnvelope.model_validate_json(row["messages"][2]["content"])

    expanded = build_expanded_sft_corpus()
    assert len(expanded) == 1024
    verify_no_leakage(expanded, eval_set)
    raw_t, _ = export_adaption_raw_jsonl(tmp_path, expanded=True)
    raw_lines = raw_t.read_text(encoding="utf-8").splitlines()
    assert len(raw_lines) == 1024
    for line in raw_lines[:50] + raw_lines[-10:]:
        row = json.loads(line)
        assert "prompt" in row and "completion" in row
        InvestorTurnEnvelope.model_validate_json(row["completion"])


def test_adaption_blocks_when_budget_zero_and_baseline_eval_runs() -> None:
    guard = CreditGuard(offline_mode=False, budgets={"adaption": 0})
    client = AdaptionClient(api_key="dummy-adaption-test-key", guard=guard)
    est = client.estimate_run(dataset_rows=12, epochs=3)
    assert not est.can_execute
    assert est.estimated_units == 43200
    with pytest.raises(BudgetExceededError):
        client.launch_training(dataset_rows=12, epochs=3)

    report = run_baseline_eval(use_live_provider=False)
    assert report["train_rows"] == 12
    assert report["eval_rows"] == 12
    assert report["schema_valid_rate"] == 1.0
    assert "tactical_bluff_accuracy" in report
    assert "by_category" in report
    assert report["adaption_can_execute"] is False


def test_adaption_sdk_read_only_quote_and_launch_guard() -> None:
    class _FakeModel:
        def __init__(self, mid: str) -> None:
            self.id = mid

    class _FakeDatasets:
        def list(self) -> object:
            return type("D", (), {"datasets": []})()

        def invent(self, **_kwargs: object) -> object:
            return type("I", (), {"estimated_credits": 10.0, "available_credits": 1250.0})()

    class _FakeTrainingModels:
        def list(self) -> object:
            return type("T", (), {"models": [_FakeModel("Qwen/Qwen3.5-9B")]})()

    class _FakeSDK:
        datasets = _FakeDatasets()
        training_models = _FakeTrainingModels()

    guard = CreditGuard(offline_mode=False, budgets={"adaption": 0})
    client = AdaptionClient(
        api_key="dummy-adaption-test-key",  # pragma: allowlist secret
        guard=guard,
        sdk_client=_FakeSDK(),
    )
    ro = client.verify_read_only()
    assert ro.ok
    assert ro.training_models == ["Qwen/Qwen3.5-9B"]

    quote = client.estimate_invent_cost(dataset_prompt="PitchTrial investor turns", rows=100)
    assert quote.ok
    assert quote.estimated_credits == 10.0
    assert quote.available_credits == 1250.0
    assert "BUDGET_ADAPTION=0" in quote.reason

    with pytest.raises(BudgetExceededError):
        client.launch_autoscientist(
            dataset_id="ds_1", model="Qwen/Qwen3.5-9B", estimated_credits=10.0
        )
