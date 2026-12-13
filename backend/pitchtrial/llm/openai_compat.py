"""OpenAI-compatible HTTP LLM provider with CreditGuard, timeouts, and retries."""

from __future__ import annotations

import logging
import random
import time
from typing import Any

import httpx

from pitchtrial.llm.guard import CreditGuard, ProviderName
from pitchtrial.llm.provider import LLMCallMetadata, ProviderError

logger = logging.getLogger("pitchtrial.llm")

_RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


class OpenAICompatProvider:
    """OpenAI-compatible chat completions client supporting Groq, Featherless, Prune, Ollama."""

    def __init__(
        self,
        *,
        provider_name: ProviderName,
        base_url: str,
        api_key: str,
        model_name: str,
        guard: CreditGuard,
        timeout_seconds: float = 20.0,
        max_retries: int = 2,
        is_prune_gateway: bool = False,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model_name = model_name
        self.guard = guard
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.is_prune_gateway = is_prune_gateway
        self._transport = transport

    def _build_headers(self, disable_cache: bool) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key or 'ollama'}",
        }
        if self.is_prune_gateway:
            headers["X-Prune-Cache"] = "off" if disable_cache else "semantic"
        return headers

    def _build_payload(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        # Groq converts temperature=0 to 1e-8; keep positive safe float.
        safe_temp = max(1e-6, temperature) if temperature <= 0 else temperature
        return {
            "model": self.model_name,
            "messages": messages,
            "temperature": safe_temp,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }

    def generate_text(
        self,
        messages: list[dict[str, str]],
        purpose: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 800,
        disable_cache: bool = True,
    ) -> tuple[str, LLMCallMetadata]:
        if not self.model_name:
            raise ProviderError(f"Model name not configured for provider '{self.provider_name}'.")
        if self.provider_name in {"groq", "featherless", "prune", "adaption"} and not self._api_key:
            raise ProviderError(f"Missing API key for provider '{self.provider_name}'.")

        estimated_units = (
            1
            if self.provider_name == "adaption"
            else max(200, sum(len(m.get("content", "")) // 3 for m in messages) + max_tokens)
        )
        self.guard.check_or_raise(self.provider_name, estimated_units, purpose)

        url = f"{self.base_url}/chat/completions"
        headers = self._build_headers(disable_cache=disable_cache)
        payload = self._build_payload(messages, temperature=temperature, max_tokens=max_tokens)

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds, transport=self._transport
                ) as client:
                    resp = client.post(url, headers=headers, json=payload)
                latency_ms = (time.perf_counter() - t0) * 1000.0
                if resp.status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    time.sleep(min(2.0, (0.25 * (2**attempt)) + random.uniform(0.02, 0.15)))
                    continue
                if resp.status_code >= 400:
                    raise ProviderError(
                        f"Provider '{self.provider_name}' returned HTTP {resp.status_code}."
                    )
                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    raise ProviderError(f"Provider '{self.provider_name}' returned no choices.")
                content = str(choices[0]["message"]["content"])
                usage = data.get("usage") or {}
                prompt_toks = usage.get("prompt_tokens")
                comp_toks = usage.get("completion_tokens")
                total_toks = usage.get("total_tokens")
                recorded_units = (
                    1
                    if self.provider_name == "adaption"
                    else (total_toks if isinstance(total_toks, int) else None)
                )
                self.guard.record(
                    self.provider_name,
                    purpose,
                    estimated_units,
                    recorded_units,
                    latency_ms=latency_ms,
                    model=self.model_name,
                )
                meta = LLMCallMetadata(
                    provider=self.provider_name,
                    model=self.model_name,
                    latency_ms=latency_ms,
                    prompt_tokens=prompt_toks if isinstance(prompt_toks, int) else None,
                    completion_tokens=comp_toks if isinstance(comp_toks, int) else None,
                    total_tokens=total_toks if isinstance(total_toks, int) else None,
                    cache_status="off" if disable_cache else "enabled",
                )
                return content, meta
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(min(2.0, (0.25 * (2**attempt)) + random.uniform(0.02, 0.15)))
                    continue
                raise ProviderError(
                    f"Provider '{self.provider_name}' transport/timeout error: {type(exc).__name__}"
                ) from exc
            except (KeyError, ValueError, TypeError) as exc:
                raise ProviderError(
                    f"Malformed response payload from '{self.provider_name}': {type(exc).__name__}"
                ) from exc

        raise ProviderError(f"Provider '{self.provider_name}' failed: {last_err}")
