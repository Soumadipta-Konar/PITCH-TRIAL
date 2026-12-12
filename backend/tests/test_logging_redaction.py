"""Secret and PII redaction tests for structured logging."""

from __future__ import annotations

import json
import logging

from pitchtrial.logging import RedactingJsonFormatter, redact_text


def test_redact_text_masks_known_patterns_and_extra_secrets() -> None:
    raw = (
        "Calling with sk-1234567890abcdef and gsk_abcd1234567890 "
        "and custom MY_SUPER_SECRET_VALUE for user founder@example.com"
    )
    redacted = redact_text(raw, extra_secrets=["MY_SUPER_SECRET_VALUE"])
    assert "sk-1234567890abcdef" not in redacted
    assert "gsk_abcd1234567890" not in redacted
    assert "MY_SUPER_SECRET_VALUE" not in redacted
    assert "founder@example.com" not in redacted
    assert "[REDACTED]" in redacted
    assert "[REDACTED_EMAIL]" in redacted


def test_json_formatter_emits_redacted_json() -> None:
    formatter = RedactingJsonFormatter(extra_secrets=["secret_token_999"])
    record = logging.LogRecord(
        name="pitchtrial.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Provider key secret_token_999 failed for alice@startup.in",
        args=(),
        exc_info=None,
    )
    record.correlation_id = "corr-123"
    parsed = json.loads(formatter.format(record))
    assert parsed["correlation_id"] == "corr-123"
    assert "secret_token_999" not in parsed["message"]
    assert "alice@startup.in" not in parsed["message"]
