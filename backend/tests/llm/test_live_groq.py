"""Live smoke test for Groq API (skipped automatically in offline mode or without key)."""

from __future__ import annotations

import pytest

from pitchtrial.config import Settings
from pitchtrial.llm.guard import CreditGuard
from pitchtrial.llm.openai_compat import OpenAICompatProvider
from pitchtrial.llm.provider import generate_structured_with_repair
from pitchtrial.llm.schemas import InvestorTurnEnvelope


def test_groq_live_structured_smoke() -> None:
    cfg = Settings()
    key = cfg.groq_api_key.get_secret_value()
    if cfg.pitchtrial_offline_mode or not key or cfg.budget_groq <= 0:
        pytest.skip("Live Groq smoke test skipped (offline mode, missing key, or budget=0).")

    guard = CreditGuard.from_settings(cfg)
    provider = OpenAICompatProvider(
        provider_name="groq",
        base_url=cfg.groq_base_url,
        api_key=key,
        model_name=cfg.groq_model,
        guard=guard,
        timeout_seconds=20.0,
    )
    messages = [
        {
            "role": "system",
            "content": (
                "You are fin_skeptic, a skeptical VC investor. Return ONLY valid JSON matching: "
                '{"action": {"action_type": "ask_question", "investor_id": "fin_skeptic", '
                '"target_ids": [], "message": "<1 short question>", '
                '"rationale": "<observable reason>", "tactical_bluff": false, '
                '"cited_evidence_ids": [], "presents_factual_evidence": false}, '
                '"inferred_notes": []}'
            ),
        },
        {
            "role": "user",
            "content": "Startup Aarogya Relay asks INR 1.5Cr for 8% equity with INR 5L/mo revenue.",
        },
    ]
    env, meta = generate_structured_with_repair(
        provider,
        messages,
        InvestorTurnEnvelope,
        "stage03_live_groq_smoke",
        max_tokens=1000,
    )
    assert env.action.investor_id == "fin_skeptic"
    assert len(env.action.message) > 5
    assert meta.provider == "groq"
    assert not meta.is_mock
