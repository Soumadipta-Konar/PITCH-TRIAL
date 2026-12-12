"""Tests for local JSONL trace recording, secret redaction, and trace viewer."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.view_traces import summarize_traces  # noqa: E402

from pitchtrial.traces import TraceLogger  # noqa: E402


def test_trace_logger_redacts_secrets_and_summarizes(tmp_path: Path) -> None:
    trace_file = tmp_path / "traces.jsonl"
    tl = TraceLogger(trace_file, extra_secrets=["my_secret_value_123"])
    tl.log_call(
        correlation_id="turn-1",
        provider="groq",
        model="openai/gpt-oss-20b",
        purpose="investor_turn",
        latency_ms=142.5,
        prompt_tokens=100,
        completion_tokens=40,
        total_tokens=140,
        cache_status="off",
        guard_decision="allowed",
        note="Leaked gsk_1234567890abcdef and my_secret_value_123",
    )
    raw = trace_file.read_text(encoding="utf-8")
    assert "gsk_1234567890abcdef" not in raw
    assert "my_secret_value_123" not in raw
    assert "[REDACTED]" in raw

    summary = summarize_traces(trace_file)
    assert summary["total_events"] == 1
    assert summary["total_tokens"] == 140
    assert summary["by_provider"] == {"groq": 1}
