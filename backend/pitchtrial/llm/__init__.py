"""LLM provider abstraction, CreditGuard, schemas, and fallback routing."""

from pitchtrial.llm.guard import BudgetExceededError, CreditGuard, ProviderName, UsageEntry
from pitchtrial.llm.ollama import build_ollama_provider
from pitchtrial.llm.openai_compat import OpenAICompatProvider
from pitchtrial.llm.provider import (
    LLMCallMetadata,
    LLMProvider,
    ProviderError,
    SchemaRepairError,
    generate_structured_with_repair,
)
from pitchtrial.llm.router import MockInvestorProvider, ProviderRouter
from pitchtrial.llm.schemas import InvestorTurnAction, InvestorTurnEnvelope

__all__ = [
    "BudgetExceededError",
    "CreditGuard",
    "InvestorTurnAction",
    "InvestorTurnEnvelope",
    "LLMCallMetadata",
    "LLMProvider",
    "MockInvestorProvider",
    "OpenAICompatProvider",
    "ProviderError",
    "ProviderName",
    "ProviderRouter",
    "SchemaRepairError",
    "UsageEntry",
    "build_ollama_provider",
    "generate_structured_with_repair",
]
