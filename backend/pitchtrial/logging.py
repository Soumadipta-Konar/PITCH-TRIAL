"""Structured JSON logging with mandatory secret and PII redaction."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
    re.compile(r"gsk_[A-Za-z0-9_-]{12,}"),
    re.compile(r"pt_live_[A-Za-z0-9_-]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{12,}", re.IGNORECASE),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?([A-Za-z0-9._-]{8,})"),
)

_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def redact_text(text: str, extra_secrets: list[str] | None = None) -> str:
    """Scrub known secret patterns, configured secret values, and emails."""
    result = text
    if extra_secrets:
        for secret in extra_secrets:
            if secret and len(secret) >= 4:
                result = result.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        result = pattern.sub("[REDACTED]", result)
    result = _EMAIL_PATTERN.sub("[REDACTED_EMAIL]", result)
    return result


class RedactingJsonFormatter(logging.Formatter):
    """Emit structured JSON log records with secrets redacted."""

    def __init__(self, extra_secrets: list[str] | None = None) -> None:
        super().__init__()
        self._extra_secrets = extra_secrets or []

    def format(self, record: logging.LogRecord) -> str:
        raw_message = record.getMessage()
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(raw_message, self._extra_secrets),
        }
        correlation_id = getattr(record, "correlation_id", None)
        if correlation_id:
            payload["correlation_id"] = correlation_id
        session_id = getattr(record, "session_id", None)
        if session_id:
            payload["session_id"] = session_id
        if record.exc_info:
            exc_text = self.formatException(record.exc_info)
            payload["exception"] = redact_text(exc_text, self._extra_secrets)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(
    level: str = "INFO", extra_secrets: list[str] | None = None
) -> logging.Logger:
    """Configure root pitchtrial logger with JSON redacting output."""
    logger = logging.getLogger("pitchtrial")
    logger.setLevel(level.upper())
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingJsonFormatter(extra_secrets=extra_secrets))
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.propagate = False
    return logger
