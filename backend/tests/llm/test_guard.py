"""Tests for CreditGuard budget enforcement and offline kill switch."""

from __future__ import annotations

import pytest

from pitchtrial.llm.guard import BudgetExceededError, CreditGuard


def test_offline_mode_blocks_remote_providers_but_allows_ollama() -> None:
    guard = CreditGuard(offline_mode=True, budgets={"groq": 10_000})
    guard.check_or_raise("ollama", 5000, "local_turn")
    with pytest.raises(BudgetExceededError):
        guard.check_or_raise("groq", 500, "remote_turn")


def test_budget_zero_blocks_provider_and_tracks_spend() -> None:
    guard = CreditGuard(offline_mode=False, budgets={"groq": 1000, "featherless": 0})
    with pytest.raises(BudgetExceededError):
        guard.check_or_raise("featherless", 100, "unapproved")

    guard.check_or_raise("groq", 600, "turn_1")
    guard.record("groq", "turn_1", 600, 550)
    assert guard.remaining("groq") == 450

    with pytest.raises(BudgetExceededError):
        guard.check_or_raise("groq", 500, "turn_2")
