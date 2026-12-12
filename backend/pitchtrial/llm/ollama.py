"""Local zero-cost Ollama provider adapter."""

from __future__ import annotations

import httpx

from pitchtrial.llm.guard import CreditGuard
from pitchtrial.llm.openai_compat import OpenAICompatProvider


def build_ollama_provider(
    *,
    base_url: str,
    model_name: str,
    guard: CreditGuard,
    timeout_seconds: float = 12.0,
    transport: httpx.BaseTransport | None = None,
) -> OpenAICompatProvider:
    """Create an OpenAI-compatible client targeting a local Ollama daemon."""
    return OpenAICompatProvider(
        provider_name="ollama",
        base_url=base_url,
        api_key="ollama",
        model_name=model_name,
        guard=guard,
        timeout_seconds=timeout_seconds,
        max_retries=0,
        is_prune_gateway=False,
        transport=transport,
    )
