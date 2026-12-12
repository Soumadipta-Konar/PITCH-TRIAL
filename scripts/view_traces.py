"""CLI viewer summarizing local PitchTrial JSONL LLM traces."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def summarize_traces(trace_path: Path) -> dict[str, object]:
    if not trace_path.exists():
        return {"total_events": 0, "by_provider": {}, "total_tokens": 0, "avg_latency_ms": 0.0}

    records = [
        json.loads(line)
        for line in trace_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_provider: Counter[str] = Counter()
    by_decision: Counter[str] = Counter()
    total_tokens = 0
    latencies: list[float] = []
    for rec in records:
        by_provider[str(rec.get("provider", "unknown"))] += 1
        by_decision[str(rec.get("guard_decision", "unknown"))] += 1
        tok = rec.get("total_tokens")
        if isinstance(tok, int):
            total_tokens += tok
        lat = rec.get("latency_ms")
        if isinstance(lat, (int, float)):
            latencies.append(float(lat))

    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    return {
        "total_events": len(records),
        "by_provider": dict(by_provider),
        "by_guard_decision": dict(by_decision),
        "total_tokens": total_tokens,
        "avg_latency_ms": avg_lat,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize PitchTrial JSONL traces.")
    parser.add_argument("--path", type=Path, default=Path("logs/traces.jsonl"))
    args = parser.parse_args()
    print(json.dumps(summarize_traces(args.path), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
