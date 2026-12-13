"""Zero-spend live verification for Adaption Labs SDK & estimate=True quote (HA-007)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from training.adaption_client import AdaptionClient  # noqa: E402

from pitchtrial.config import Settings  # noqa: E402


@pytest.mark.live
def test_live_adaption_zero_spend_verify_and_estimate() -> None:
    settings = Settings()
    if settings.pitchtrial_offline_mode or not settings.adaption_api_key.get_secret_value():
        pytest.skip(
            "Adaption live test requires ADAPTION_API_KEY and PITCHTRIAL_OFFLINE_MODE=false"
        )

    client = AdaptionClient.from_settings(settings)
    ro = client.verify_read_only()
    assert ro.ok, ro.reason
    assert ro.models_count >= 1

    quote = client.estimate_invent_cost(
        dataset_prompt="Adversarial startup investor negotiation multi-agent JSON turns.",
        rows=100,
    )
    assert quote.ok, quote.reason
    assert quote.available_credits is not None and quote.available_credits > 0
    assert quote.estimated_credits is not None and quote.estimated_credits > 0
