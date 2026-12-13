"""Budget-guarded Adaption Labs client, $0 cost estimator, and AutoScientist wrapper (HA-007)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import httpx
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


@dataclass(frozen=True)
class AdaptionQuote:
    ok: bool
    available_credits: float | None = None
    estimated_credits: float | None = None
    models_count: int = 0
    datasets_count: int = 0
    training_models: list[str] = field(default_factory=list)
    reason: str = ""


class AdaptionClient:
    """Wrapper around Adaption Labs API (https://api.prod.adaptionlabs.ai) guarded by Budget."""

    def __init__(
        self,
        *,
        api_key: str,
        guard: CreditGuard,
        base_url: str = "https://api.prod.adaptionlabs.ai",
        sdk_client: Any | None = None,
    ) -> None:
        self._api_key = api_key
        self.guard = guard
        self.base_url = base_url.rstrip("/")
        self._sdk_client = sdk_client

    @classmethod
    def from_settings(cls, settings: Settings, guard: CreditGuard | None = None) -> AdaptionClient:
        return cls(
            api_key=settings.adaption_api_key.get_secret_value(),
            guard=guard or CreditGuard.from_settings(settings),
            base_url=settings.adaption_base_url,
        )

    def _get_sdk(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client
        from adaption import Adaption

        self._sdk_client = Adaption(api_key=self._api_key, base_url=self.base_url)
        return self._sdk_client

    def verify_read_only(self) -> AdaptionQuote:
        """Execute $0 read-only checks against Adaption datasets and training models endpoints."""
        if self.guard.offline_mode:
            return AdaptionQuote(
                ok=False, reason="PITCHTRIAL_OFFLINE_MODE=true blocks remote Adaption calls."
            )
        if not self._api_key:
            return AdaptionQuote(ok=False, reason="Missing ADAPTION_API_KEY (HA-007).")
        try:
            sdk = self._get_sdk()
            ds = sdk.datasets.list()
            tm = sdk.training_models.list()
            datasets_count = len(getattr(ds, "datasets", []) or [])
            model_ids = [
                str(m.id)
                for m in (getattr(tm, "models", []) or [])
                if getattr(m, "id", None)
            ]
            return AdaptionQuote(
                ok=True,
                models_count=len(model_ids),
                datasets_count=datasets_count,
                training_models=model_ids,
                reason="Authenticated $0 read-only verification succeeded.",
            )
        except (ImportError, OSError, ValueError, RuntimeError, httpx.HTTPError) as exc:
            return AdaptionQuote(
                ok=False, reason=f"Adaption read-only check failed: {type(exc).__name__}"
            )

    def estimate_invent_cost(
        self,
        *,
        dataset_prompt: str,
        rows: int = 100,
    ) -> AdaptionQuote:
        """Query Adaption datasets.invent(estimate=True) at $0 cost before spending credits."""
        if self.guard.offline_mode:
            return AdaptionQuote(
                ok=False, reason="PITCHTRIAL_OFFLINE_MODE=true blocks remote Adaption calls."
            )
        if not self._api_key:
            return AdaptionQuote(ok=False, reason="Missing ADAPTION_API_KEY (HA-007).")
        try:
            sdk = self._get_sdk()
            res = sdk.datasets.invent(
                dataset_prompt=dataset_prompt,
                rows=rows,
                training_type="instruction_dataset",
                estimate=True,
            )
            est = getattr(res, "estimated_credits", None)
            avail = getattr(res, "available_credits", None)
            remaining_budget = self.guard.remaining("adaption")
            within_budget = est is not None and math.ceil(float(est)) <= remaining_budget
            msg = (
                "Within approved BUDGET_ADAPTION."
                if within_budget
                else (
                    f"Estimate ({est} credits) exceeds approved BUDGET_ADAPTION={remaining_budget}. "
                    "Set BUDGET_ADAPTION after human approval before launching."
                )
            )
            return AdaptionQuote(
                ok=True,
                available_credits=float(avail) if avail is not None else None,
                estimated_credits=float(est) if est is not None else None,
                reason=msg,
            )
        except (ImportError, OSError, ValueError, RuntimeError, httpx.HTTPError) as exc:
            return AdaptionQuote(ok=False, reason=f"Adaption estimate failed: {type(exc).__name__}")

    def upload_raw_jsonl(
        self,
        path: str | Any,
        *,
        name: str,
        wait_seconds: float = 90.0,
    ) -> str:
        """Upload a prompt/completion JSONL file in raw mode ($0) and await readiness."""
        if self.guard.offline_mode:
            raise BudgetExceededError(
                "PITCHTRIAL_OFFLINE_MODE=true blocks remote Adaption dataset upload."
            )
        if not self._api_key:
            raise BudgetExceededError("Missing ADAPTION_API_KEY (HA-007).")
        sdk = self._get_sdk()
        up = sdk.datasets.upload_file(
            path,
            name=name,
            processing_mode="raw",
            column_mapping={"prompt": "prompt", "completion": "completion"},
        )
        sdk.datasets.wait_for_completion(up.dataset_id, timeout=wait_seconds)
        return str(up.dataset_id)

    def get_autoscientist_run(self, experiment_id: str) -> Any:
        """Fetch current status & metrics of an AutoScientist run ($0 read call)."""
        if not self._api_key:
            raise BudgetExceededError("Missing ADAPTION_API_KEY (HA-007).")
        return self._get_sdk().autoscientist.get(experiment_id)

    def launch_autoscientist(
        self,
        *,
        dataset_id: str,
        model: str,
        estimated_credits: float,
        training_method: str = "instruction",
        data_format: str = "instruction",
        column_mapping: dict[str, str] | None = None,
        max_iterations: int = 1,
        idempotency_key: str | None = None,
    ) -> Any:
        """Launch AutoScientist training strictly after CreditGuard unit/credit approval."""
        units = max(1, math.ceil(estimated_credits))
        self.guard.check_or_raise("adaption", units, "autoscientist_train")
        if not self._api_key:
            raise BudgetExceededError("Missing ADAPTION_API_KEY (HA-007).")
        sdk = self._get_sdk()
        kwargs: dict[str, Any] = {
            "dataset_id": dataset_id,
            "model": model,
            "training_method": training_method,
            "data_format": data_format,
            "max_iterations": max_iterations,
            "augmentation_domain_rows": 0,
            "augmentation_general_rows": 0,
        }
        if column_mapping:
            kwargs["column_mapping"] = column_mapping
        if idempotency_key:
            kwargs["idempotency_key"] = idempotency_key
        run = sdk.autoscientist.create(**kwargs)
        self.guard.record("adaption", "autoscientist_train", units, units, model=model)
        return run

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
        raise NotImplementedError(
            "Use estimate_invent_cost() + upload + launch_autoscientist() with approved dataset_id."
        )
