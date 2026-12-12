"""Live smoke test for Prune gateway (skipped automatically if offline/unconfigured)."""

from __future__ import annotations

import pytest

from pitchtrial.config import Settings
from pitchtrial.llm.guard import CreditGuard
from pitchtrial.llm.openai_compat import OpenAICompatProvider
from pitchtrial.llm.provider import generate_structured_with_repair
from pitchtrial.llm.schemas import InvestorTurnEnvelope


def test_prune_live_structured_smoke() -> None:
    cfg = Settings()
    key = cfg.prune_api_key.get_secret_value()
    if cfg.pitchtrial_offline_mode or not key or cfg.budget_prune <= 0:
        pytest.skip("Live Prune smoke test skipped (offline mode, missing key, or budget=0).")

    guard = CreditGuard.from_settings(cfg)
    provider = OpenAICompatProvider(
        provider_name="prune",
        base_url=cfg.prune_base_url,
        api_key=key,
        model_name=cfg.prune_model,
        guard=guard,
        is_prune_gateway=True,
        timeout_seconds=25.0,
    )
    messages = [
        {
            "role": "system",
            "content": (
                "You are tech_skeptic, a skeptical VC investor. Return ONLY valid JSON matching: "
                '{"action": {"action_type": "ask_question", "investor_id": "tech_skeptic", '
                '"target_ids": [], "message": "<1 short question>", '
                '"rationale": "<observable reason>", "tactical_bluff": false, '
                '"cited_evidence_ids": [], "presents_factual_evidence": false}, '
                '"inferred_notes": []}'
            ),
        },
        {
            "role": "user",
            "content": "Startup claims distributed multi-agent AI triage for offline clinics.",
        },
    ]
    env, meta = generate_structured_with_repair(
        provider,
        messages,
        InvestorTurnEnvelope,
        "stage03_live_prune_smoke",
        max_tokens=1000,
        disable_cache=True,
    )
    assert env.action.investor_id == "tech_skeptic"
    assert len(env.action.message) > 5
    assert meta.provider == "prune"
    assert meta.cache_status == "off"
    assert not meta.is_mock
