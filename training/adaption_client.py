"""Budget-guarded Adaption Labs client and worst-case run estimator (HA-007)."""

from __future__ import annotations

from dataclasses import dataclass

from pitchtrial.config import Settings
from pitchtrial.llm.guard import BudgetExceededError, CreditGuard


@dataclass(frozen=True)
class AdaptionEstimate:
    dataset_rows: int
    epochs: int
    estimated_units: int
    approved_budget: int
    can_execute: bool
    reason: str


class AdaptionClient:
    """Wrapper around Adaption Labs API (https://api.prod.adaptionlabs.ai) guarded by Budget."""

    def __init__(
        self,
        *,
        api_key: str,
        guard: CreditGuard,
        base_url: str = "https://api.prod.adaptionlabs.ai",
    ) -> None:
        self._api_key = api_key
        self.guard = guard
        self.base_url = base_url.rstrip("/")

    @classmethod
    def from_settings(cls, settings: Settings, guard: CreditGuard | None = None) -> AdaptionClient:
        return cls(
            api_key=settings.adaption_api_key.get_secret_value(),
            guard=guard or CreditGuard.from_settings(settings),
        )

    def estimate_run(self, *, dataset_rows: int, epochs: int = 3) -> AdaptionEstimate:
        # Conservative worst-case unit estimate: ~1200 units per example-epoch.
        estimated = max(1, dataset_rows) * max(1, epochs) * 1200
        remaining = self.guard.remaining("adaption")
        if self.guard.offline_mode:
            return AdaptionEstimate(
                dataset_rows=dataset_rows,
                epochs=epochs,
                estimated_units=estimated,
                approved_budget=remaining,
                can_execute=False,
                reason="PITCHTRIAL_OFFLINE_MODE=true blocks remote Adaption training.",
            )
        if not self._api_key:
            return AdaptionEstimate(
                dataset_rows=dataset_rows,
                epochs=epochs,
                estimated_units=estimated,
                approved_budget=remaining,
                can_execute=False,
                reason="Missing ADAPTION_API_KEY (HA-007).",
            )
        if estimated > remaining:
            return AdaptionEstimate(
                dataset_rows=dataset_rows,
                epochs=epochs,
                estimated_units=estimated,
                approved_budget=remaining,
                can_execute=False,
                reason=(
                    f"Worst-case estimate ({estimated} units) exceeds approved "
                    f"BUDGET_ADAPTION ({remaining}). Human approval required (HA-007)."
                ),
            )
        return AdaptionEstimate(
            dataset_rows=dataset_rows,
            epochs=epochs,
            estimated_units=estimated,
            approved_budget=remaining,
            can_execute=True,
            reason="Within approved budget.",
        )

    def launch_training(self, *, dataset_rows: int, epochs: int = 3) -> None:
        est = self.estimate_run(dataset_rows=dataset_rows, epochs=epochs)
        if not est.can_execute:
            raise BudgetExceededError(est.reason)
        # Actual network launch intentionally deferred until HA-007 confirms key & deployment path.
        raise NotImplementedError("Adaption execution requires verified deployment target (HA-007).")
