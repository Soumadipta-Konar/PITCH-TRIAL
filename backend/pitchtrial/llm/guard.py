"""CreditGuard: metered API budget enforcement, offline kill-switch, and usage ledger."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock
from typing import Literal

from pitchtrial.config import Settings

ProviderName = Literal["ollama", "groq", "featherless", "prune", "gnani", "adaption", "mock"]


class BudgetExceededError(RuntimeError):
    """Raised when an operation would exceed the approved provider budget or offline mode."""


@dataclass(frozen=True)
class UsageEntry:
    timestamp: str
    provider: ProviderName
    purpose: str
    estimated_units: int
    actual_units: int | None
    latency_ms: float | None = None
    model: str | None = None


@dataclass
class CreditGuard:
    """Thread-safe per-provider unit budget guard."""

    offline_mode: bool = True
    budgets: dict[str, int] = field(default_factory=dict)
    spent: dict[str, int] = field(default_factory=dict)
    entries: list[UsageEntry] = field(default_factory=list)
    _lock: Lock = field(default_factory=Lock, repr=False)

    @classmethod
    def from_settings(cls, settings: Settings) -> CreditGuard:
        return cls(
            offline_mode=settings.pitchtrial_offline_mode,
            budgets={
                "ollama": 10_000_000_000,  # Local $0 compute
                "mock": 10_000_000_000,
                "groq": settings.budget_groq,
                "featherless": settings.budget_featherless,
                "prune": settings.budget_prune,
                "gnani": settings.budget_gnani,
                "adaption": settings.budget_adaption,
            },
        )

    def remaining(self, provider: ProviderName) -> int:
        if provider in {"ollama", "mock"}:
            return 10_000_000_000
        with self._lock:
            return max(0, self.budgets.get(provider, 0) - self.spent.get(provider, 0))

    def check_or_raise(self, provider: ProviderName, estimated_units: int, purpose: str) -> None:
        if provider in {"ollama", "mock"}:
            return
        if self.offline_mode:
            raise BudgetExceededError(
                f"PITCHTRIAL_OFFLINE_MODE=true blocks remote provider '{provider}' for '{purpose}'."
            )
        with self._lock:
            budget = self.budgets.get(provider, 0)
            used = self.spent.get(provider, 0)
            if budget <= 0:
                raise BudgetExceededError(
                    f"Provider '{provider}' has budget=0; human approval required."
                )
            if used + estimated_units > budget:
                raise BudgetExceededError(
                    f"Provider '{provider}' budget exceeded: {used} + {estimated_units} > {budget}."
                )

    def record(
        self,
        provider: ProviderName,
        purpose: str,
        estimated_units: int,
        actual_units: int | None,
        *,
        latency_ms: float | None = None,
        model: str | None = None,
    ) -> UsageEntry:
        units_to_charge = actual_units if actual_units is not None else estimated_units
        entry = UsageEntry(
            timestamp=datetime.now(UTC).isoformat(),
            provider=provider,
            purpose=purpose,
            estimated_units=estimated_units,
            actual_units=actual_units,
            latency_ms=latency_ms,
            model=model,
        )
        with self._lock:
            if provider not in {"ollama", "mock"}:
                self.spent[provider] = self.spent.get(provider, 0) + max(0, units_to_charge)
            self.entries.append(entry)
        return entry
