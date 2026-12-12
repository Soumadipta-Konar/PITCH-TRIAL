"""Local JSONL trace recorder for LLM calls and CreditGuard decisions (Section 6.8)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from pitchtrial.logging import redact_text


@dataclass(frozen=True)
class TraceRecord:
    timestamp: str
    correlation_id: str
    provider: str
    model: str
    purpose: str
    latency_ms: float
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    cache_status: str
    repaired: bool
    is_mock: bool
    guard_decision: str
    session_id: str | None = None
    round_num: int | None = None
    note: str = ""


class TraceLogger:
    """Thread-safe redacting JSONL trace writer (never writes secrets or private objectives)."""

    def __init__(
        self, path: Path | str | None = None, extra_secrets: list[str] | None = None
    ) -> None:
        self.path = Path(path) if path is not None else None
        self._extra_secrets = extra_secrets or []
        self._lock = Lock()

    def write(self, record: TraceRecord) -> None:
        if self.path is None:
            return
        payload = asdict(record)
        payload["purpose"] = redact_text(record.purpose, self._extra_secrets)
        payload["note"] = redact_text(record.note, self._extra_secrets)
        if "private_objectives" in payload["note"]:
            payload["note"] = "[REDACTED_PRIVATE_STATE]"
        line = json.dumps(payload, ensure_ascii=False)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    def log_call(
        self,
        *,
        correlation_id: str,
        provider: str,
        model: str,
        purpose: str,
        latency_ms: float,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        total_tokens: int | None = None,
        cache_status: str = "off",
        repaired: bool = False,
        is_mock: bool = False,
        guard_decision: str = "allowed",
        session_id: str | None = None,
        round_num: int | None = None,
        note: str = "",
    ) -> TraceRecord:
        rec = TraceRecord(
            timestamp=datetime.now(UTC).isoformat(),
            correlation_id=correlation_id,
            provider=provider,
            model=model,
            purpose=purpose,
            latency_ms=round(latency_ms, 2),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cache_status=cache_status,
            repaired=repaired,
            is_mock=is_mock,
            guard_decision=guard_decision,
            session_id=session_id,
            round_num=round_num,
            note=note[:200],
        )
        self.write(rec)
        return rec
