"""Stage 09 budget-guarded Adaption Labs upload, AutoScientist launch, and status helper."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pitchtrial.config import Settings

from training.adaption_client import AdaptionClient
from training.dataset import export_adaption_raw_jsonl


def main() -> int:
    parser = argparse.ArgumentParser(description="PitchTrial Adaption Labs runner (HA-007)")
    parser.add_argument("--launch", action="store_true", help="Upload 1024 rows & launch 1-cycle SFT")
    parser.add_argument("--dataset-id", default="", help="Optional existing succeeded dataset ID")
    parser.add_argument("--status", default="", help="Check an existing AutoScientist run ID")
    parser.add_argument("--model", default="Qwen/Qwen3.5-2B", help="Base model for AutoScientist")
    parser.add_argument(
        "--estimated-credits",
        type=float,
        default=15.0,
        help="Worst-case credit cap checked against BUDGET_ADAPTION before launch",
    )
    args = parser.parse_args()

    settings = Settings()
    client = AdaptionClient.from_settings(settings)

    if args.status:
        run = client.get_autoscientist_run(args.status)
        quote = client.estimate_invent_cost(dataset_prompt="balance check", rows=100)
        print(
            json.dumps(
                {
                    "id": run.id,
                    "status": run.status,
                    "model": run.model,
                    "iterations_completed": run.iterations_completed,
                    "max_iterations": run.max_iterations,
                    "best_win_rate": run.best_win_rate,
                    "download_available": run.download_available,
                    "available_credits": quote.available_credits,
                    "error": run.error,
                },
                indent=2,
            )
        )
        return 0

    before = client.estimate_invent_cost(dataset_prompt="balance check", rows=100)
    if not args.launch:
        ro = client.verify_read_only()
        print(
            json.dumps(
                {
                    "read_only_ok": ro.ok,
                    "models_count": ro.models_count,
                    "available_credits": before.available_credits,
                    "budget_adaption": settings.budget_adaption,
                },
                indent=2,
            )
        )
        return 0

    ds_id = args.dataset_id.strip()
    if not ds_id:
        raw_train, _ = export_adaption_raw_jsonl(
            ROOT / "data" / "runtime" / "adaption", expanded=True
        )
        ds_id = client.upload_raw_jsonl(raw_train, name="pitchtrial-investor-turns-1024-v1")
    run = client.launch_autoscientist(
        dataset_id=ds_id,
        model=args.model,
        estimated_credits=args.estimated_credits,
        training_method="instruction",
        data_format="instruction",
        column_mapping={"prompt": "original_prompt", "completion": "original_completion"},
        max_iterations=1,
        idempotency_key="pitchtrial-qwen35-2b-1024-v1",
    )
    after = client.estimate_invent_cost(dataset_prompt="balance check", rows=100)
    print(
        json.dumps(
            {
                "dataset_id": ds_id,
                "experiment_id": run.id,
                "status": run.status,
                "model": run.model,
                "max_iterations": run.max_iterations,
                "credits_before": before.available_credits,
                "credits_after": after.available_credits,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
