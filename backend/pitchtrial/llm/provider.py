"""LLM provider interfaces, call metadata, and structured-output repair wrapper."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from pitchtrial.llm.guard import ProviderName

TModel = TypeVar("TModel", bound=BaseModel)

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


class ProviderError(RuntimeError):
    """Base error for provider failures (never includes secrets)."""


class SchemaRepairError(ProviderError):
    """Raised when model output fails Pydantic validation after repair retry."""


@dataclass(frozen=True)
class LLMCallMetadata:
    provider: ProviderName
    model: str
    latency_ms: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    cache_status: str = "disabled"
    repaired: bool = False
    is_mock: bool = False


class LLMProvider(Protocol):
    """Protocol for structured chat-completion providers."""

    provider_name: ProviderName
    model_name: str

    def generate_text(
        self,
        messages: list[dict[str, str]],
        purpose: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 800,
        disable_cache: bool = True,
    ) -> tuple[str, LLMCallMetadata]: ...


def extract_json_object(raw_text: str) -> str:
    """Extract raw JSON object string from plain or markdown-fenced output."""
    text = raw_text.strip()
    if text.startswith("{") and text.endswith("}"):
        return text
    match = _JSON_BLOCK_RE.search(text)
    if match:
        return match.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def generate_structured_with_repair(
    provider: LLMProvider,
    messages: list[dict[str, str]],
    schema_model: type[TModel],
    purpose: str,
    *,
    temperature: float = 0.2,
    max_tokens: int = 1000,
    disable_cache: bool = True,
) -> tuple[TModel, LLMCallMetadata]:
    """Call provider and validate JSON against schema_model with at most 1 repair retry."""
    raw_text, meta = provider.generate_text(
        messages,
        purpose=purpose,
        temperature=temperature,
        max_tokens=max_tokens,
        disable_cache=disable_cache,
    )
    try:
        parsed = schema_model.model_validate_json(extract_json_object(raw_text))
        return parsed, meta
    except (ValidationError, ValueError) as first_err:
        repair_messages = list(messages)
        if raw_text.strip():
            repair_messages.append({"role": "assistant", "content": raw_text[:1500]})
        repair_messages.append(
            {
                "role": "user",
                "content": (
                    "Your previous output failed strict JSON schema validation with error:\n"
                    f"{first_err}\n\n"
                    "Return ONLY a valid compact JSON object matching the schema. "
                    f"Schema properties: {json.dumps(schema_model.model_json_schema())[:1800]}"
                ),
            }
        )
        repaired_text, repair_meta = provider.generate_text(
            repair_messages,
            purpose=f"{purpose}:schema_repair",
            temperature=0.1,
            max_tokens=max(max_tokens, 1200),
            disable_cache=True,
        )
        try:
            parsed = schema_model.model_validate_json(extract_json_object(repaired_text))
            combined_meta = LLMCallMetadata(
                provider=repair_meta.provider,
                model=repair_meta.model,
                latency_ms=meta.latency_ms + repair_meta.latency_ms,
                prompt_tokens=(meta.prompt_tokens or 0) + (repair_meta.prompt_tokens or 0) or None,
                completion_tokens=(meta.completion_tokens or 0)
                + (repair_meta.completion_tokens or 0)
                or None,
                total_tokens=(meta.total_tokens or 0) + (repair_meta.total_tokens or 0) or None,
                cache_status=repair_meta.cache_status,
                repaired=True,
                is_mock=repair_meta.is_mock,
            )
            return parsed, combined_meta
        except (ValidationError, ValueError) as second_err:
            raise SchemaRepairError(
                f"Structured validation failed after 1 repair attempt: {second_err}"
            ) from second_err
