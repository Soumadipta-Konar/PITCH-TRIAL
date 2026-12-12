"""Baseline evaluation runner on the held-out Stage 09 evaluation split."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pitchtrial.config import Settings
from pitchtrial.llm.guard import CreditGuard
from pitchtrial.llm.provider import generate_structured_with_repair
from pitchtrial.llm.router import ProviderRouter
from pitchtrial.llm.schemas import InvestorTurnEnvelope

from training.adaption_client import AdaptionClient
from training.dataset import build_splits


def run_baseline_eval(*, use_live_provider: bool = False) -> dict[str, object]:
    train, eval_set = build_splits()
    cfg = Settings()
    if use_live_provider and not cfg.pitchtrial_offline_mode:
        router = ProviderRouter.from_settings(cfg)
    else:
        router = ProviderRouter([], CreditGuard(offline_mode=True), allow_mock_fallback=True)

    schema_valid = 0
    action_match = 0
    bluff_match = 0
    cat_totals: dict[str, int] = defaultdict(int)
    cat_hits: dict[str, int] = defaultdict(int)
    provider_used = "mock"

    for ex in eval_set:
        msgs = [
            {
                "role": "system",
                "content": (
                    f"You are {ex.investor_id} on PitchTrial. Return ONLY JSON matching "
                    "InvestorTurnEnvelope with action_type in "
                    "[ask_question, challenge_claim, request_evidence, retrieve_evidence, "
                    "respond_to_investor, propose_offer, request_clarification]."
                ),
            },
            {"role": "user", "content": ex.prompt},
        ]
        if router.providers:
            env, meta = generate_structured_with_repair(
                router.providers[0],
                msgs,
                InvestorTurnEnvelope,
                f"eval_baseline:{ex.id}",
                max_tokens=600,
                disable_cache=True,
            )
        else:
            env, meta = router.generate_investor_turn(ex.investor_id, msgs, purpose=f"eval:{ex.id}")
        provider_used = meta.provider
        schema_valid += 1
        cat_totals[ex.category] += 1
        if env.action.action_type == ex.expected_action_type:
            action_match += 1
            cat_hits[ex.category] += 1
        if env.action.tactical_bluff == ex.expected_tactical_bluff:
            bluff_match += 1

    est = AdaptionClient.from_settings(cfg).estimate_run(dataset_rows=len(train), epochs=3)
    by_category = {
        cat: round(cat_hits[cat] / total, 4) for cat, total in sorted(cat_totals.items())
    }
    return {
        "train_rows": len(train),
        "eval_rows": len(eval_set),
        "provider": provider_used,
        "schema_valid_rate": round(schema_valid / len(eval_set), 4),
        "exact_action_match_rate": round(action_match / len(eval_set), 4),
        "tactical_bluff_accuracy": round(bluff_match / len(eval_set), 4),
        "by_category": by_category,
        "adaption_estimate_units": est.estimated_units,
        "adaption_can_execute": est.can_execute,
        "adaption_status": est.reason,
    }


if __name__ == "__main__":
    print(json.dumps(run_baseline_eval(use_live_provider=False), indent=2))
