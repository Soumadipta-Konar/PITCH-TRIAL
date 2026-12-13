"""Contract, retry, schema-repair, and fallback chain tests using httpx.MockTransport."""

from __future__ import annotations

import json

import httpx

from pitchtrial.llm.guard import CreditGuard
from pitchtrial.llm.openai_compat import OpenAICompatProvider
from pitchtrial.llm.provider import generate_structured_with_repair
from pitchtrial.llm.router import ProviderRouter
from pitchtrial.llm.schemas import (
    AskQuestionAction,
    InvestorTurnEnvelope,
    RequestClarificationAction,
)


def test_openai_compat_contract_and_prune_cache_header() -> None:
    seen_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.update({k.lower(): v for k, v in request.headers.items()})
        body = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "action": {
                                    "action_type": "ask_question",
                                    "investor_id": "fin_skeptic",
                                    "target_ids": ["C1"],
                                    "message": "Show monthly bank breakdown.",
                                    "rationale": "Checking C1 revenue.",
                                },
                                "inferred_notes": [],
                            }
                        )
                    }
                }
            ],
            "usage": {"prompt_tokens": 50, "completion_tokens": 30, "total_tokens": 80},
        }
        return httpx.Response(200, json=body)

    guard = CreditGuard(offline_mode=False, budgets={"prune": 1000})
    provider = OpenAICompatProvider(
        provider_name="prune",
        base_url="https://api.withprune.com/v1",
        api_key="test-key",  # pragma: allowlist secret
        model_name="llama-3.1-8b-instant",
        guard=guard,
        is_prune_gateway=True,
        transport=httpx.MockTransport(handler),
    )
    env, meta = generate_structured_with_repair(
        provider,
        [{"role": "user", "content": "Pitch"}],
        InvestorTurnEnvelope,
        "test_contract",
        max_tokens=200,
        disable_cache=True,
    )
    assert seen_headers.get("x-prune-cache") == "off"
    assert isinstance(env.action, AskQuestionAction)
    assert meta.total_tokens == 80
    assert guard.remaining("prune") == 920


def test_schema_violation_triggers_single_repair_retry() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            content = "not valid json at all"
        else:
            content = json.dumps(
                {
                    "action": {
                        "action_type": "ask_question",
                        "investor_id": "tech_skeptic",
                        "message": "Clarify latency.",
                        "rationale": "Repaired output.",
                    },
                    "inferred_notes": [],
                }
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}], "usage": {"total_tokens": 40}},
        )

    guard = CreditGuard(offline_mode=False, budgets={"groq": 5000})
    provider = OpenAICompatProvider(
        provider_name="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",  # pragma: allowlist secret
        model_name="llama-3.1-8b-instant",
        guard=guard,
        transport=httpx.MockTransport(handler),
    )
    env, meta = generate_structured_with_repair(
        provider,
        [{"role": "user", "content": "Pitch"}],
        InvestorTurnEnvelope,
        "repair_test",
    )
    assert calls == 2
    assert meta.repaired is True
    assert isinstance(env.action, AskQuestionAction)


def test_fallback_chain_recovers_when_primary_times_out() -> None:
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    def healthy_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "action": {
                                        "action_type": "ask_question",
                                        "investor_id": "market_detective",
                                        "message": "Who are your first 10 customers?",
                                        "rationale": "Fallback provider succeeded.",
                                    },
                                    "inferred_notes": [],
                                }
                            )
                        }
                    }
                ]
            },
        )

    guard = CreditGuard(offline_mode=False, budgets={"groq": 5000})
    primary = OpenAICompatProvider(
        provider_name="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",  # pragma: allowlist secret
        model_name="llama-3.1-8b-instant",
        guard=guard,
        max_retries=0,
        transport=httpx.MockTransport(failing_handler),
    )
    secondary = OpenAICompatProvider(
        provider_name="ollama",
        base_url="http://localhost:11434/v1",
        api_key="ollama",  # pragma: allowlist secret
        model_name="qwen2.5:7b",
        guard=guard,
        max_retries=0,
        transport=httpx.MockTransport(healthy_handler),
    )
    router = ProviderRouter([primary, secondary], guard, allow_mock_fallback=False)
    env, meta = router.generate_investor_turn(
        "market_detective", [{"role": "user", "content": "Hi"}]
    )
    assert meta.provider == "ollama"
    assert isinstance(env.action, AskQuestionAction)


def test_safe_degradation_when_all_providers_fail_and_mock_disabled() -> None:
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "down"})

    guard = CreditGuard(offline_mode=False, budgets={"groq": 5000})
    primary = OpenAICompatProvider(
        provider_name="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",  # pragma: allowlist secret
        model_name="llama-3.1-8b-instant",
        guard=guard,
        max_retries=0,
        transport=httpx.MockTransport(failing_handler),
    )
    router = ProviderRouter([primary], guard, allow_mock_fallback=False)
    env, meta = router.generate_investor_turn("fin_skeptic", [{"role": "user", "content": "Hi"}])
    assert isinstance(env.action, RequestClarificationAction)
    assert meta.is_mock is True


def test_adaption_provider_wired_first_and_tracks_credit_units() -> None:
    seen_urls: list[str] = []

    def adaption_handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "action": {
                                        "action_type": "challenge_claim",
                                        "investor_id": "fin_skeptic",
                                        "target_ids": ["C1"],
                                        "claim_id": "C1",
                                        "severity": "critical",
                                        "message": "Monthly and annual revenue contradict.",
                                        "rationale": "Numeric mismatch on C1.",
                                    },
                                    "inferred_notes": [],
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 120, "completion_tokens": 60, "total_tokens": 180},
            },
        )

    from pitchtrial.config import Settings

    settings = Settings(
        pitchtrial_offline_mode=False,
        adaption_api_key="dummy-adaption-key",  # pragma: allowlist secret
        budget_adaption=200,
        ollama_model="",
    )
    router = ProviderRouter.from_settings(
        settings, transport=httpx.MockTransport(adaption_handler), allow_mock_fallback=False
    )
    env, meta = router.generate_investor_turn(
        "fin_skeptic", [{"role": "user", "content": "Evaluate C1"}]
    )
    assert meta.provider == "adaption"
    assert meta.model == "deepseek-v4.1-flash-1017"
    assert meta.total_tokens == 180
    assert router.guard.remaining("adaption") == 199
    assert seen_urls[0] == "https://api.prod.adaptionlabs.ai/api/v1/chat/completions"
    assert env.action.action_type == "challenge_claim"
