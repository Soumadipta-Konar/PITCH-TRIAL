"""Deterministic claim extraction and Indian/numeric unit normalization."""

from __future__ import annotations

import hashlib
import re

from pitchtrial.engine.models import Claim, ClaimStatus

_AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(crore|cr|lakh|lac|l|million|m|k)?\b"
    r"(?:\s*(?:per\s+month|a\s+month|monthly|/\s*mo|/\s*month|"
    r"per\s+year|a\s+year|this\s+year|annual|annually|arr|/\s*yr|/\s*year|"
    r"per\s+quarter|quarterly|/\s*qtr))?",
    re.IGNORECASE,
)

_UNIT_MULTIPLIERS: dict[str, int] = {
    "crore": 10_000_000,
    "cr": 10_000_000,
    "lakh": 100_000,
    "lac": 100_000,
    "l": 100_000,
    "million": 1_000_000,
    "m": 1_000_000,
    "k": 1_000,
}

_PERIOD_MONTHLY = ("per month", "a month", "monthly", "/mo", "/ month", "/month")
_PERIOD_ANNUAL = ("per year", "a year", "this year", "annual", "annually", "arr", "/yr", "/ year")
_PERIOD_QUARTERLY = ("per quarter", "quarterly", "/qtr")

_METRIC_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("revenue", ("revenue", "arr", "mrr", "earned", "sales", "turnover", "billing")),
    ("cac", ("cac", "acquisition cost", "payback")),
    ("ltv", ("ltv", "lifetime value")),
    ("burn", ("burn", "runway", "monthly spend")),
    ("margin", ("gross margin", "cogs", "take rate", "net margin")),
    ("retention", ("retention", "ndr", "nrr", "churn", "renewal")),
    ("valuation", ("valuation", "valued at", "post-money", "equity")),
    ("competition", ("competitor", "competition", "no rival", "only player", "monopoly")),
    ("architecture", ("architecture", "distributed", "multi-agent", "microservices", "scale")),
    ("security", ("security", "soc2", "encryption", "sandbox", "rbi", "nbfc", "compliance")),
    ("pilots", ("pilot", "clinic", "customer", "users", "paid", "lois", "signed")),
)


def detect_metric(sentence: str) -> str:
    lower = sentence.lower()
    for metric, keywords in _METRIC_KEYWORDS:
        if any(kw in lower for kw in keywords):
            return metric
    return "general"


def normalize_inr_from_text(text: str) -> tuple[int | None, str | None, str | None]:
    """Extract and normalize monetary INR amount to annualized integer rupees.

    Returns (normalized_annual_inr, unit_label, period_label).
    """
    match = _AMOUNT_RE.search(text)
    if not match:
        return None, None, None

    raw_num = match.group(1).replace(",", "")
    try:
        value = float(raw_num)
    except ValueError:
        return None, None, None

    unit_raw = (match.group(2) or "").lower()
    multiplier = _UNIT_MULTIPLIERS.get(unit_raw, 1)

    # Guard against matching plain small integers like "14 clinics" without currency or unit.
    full_span = text[max(0, match.start() - 4) : min(len(text), match.end() + 16)].lower()
    has_currency = any(tok in full_span for tok in ("₹", "rs", "inr"))
    if not has_currency and not unit_raw:
        return None, None, None

    base_inr = round(value * multiplier)

    context_window = text[max(0, match.start() - 25) : min(len(text), match.end() + 30)].lower()
    if any(p in context_window for p in _PERIOD_MONTHLY):
        period = "monthly"
        annual_inr = base_inr * 12
    elif any(p in context_window for p in _PERIOD_QUARTERLY):
        period = "quarterly"
        annual_inr = base_inr * 4
    elif any(p in context_window for p in _PERIOD_ANNUAL):
        period = "annual"
        annual_inr = base_inr
    else:
        period = "point_in_time"
        annual_inr = base_inr

    return annual_inr, unit_raw or "inr", period


def extract_claims_from_text(
    text: str,
    *,
    round_made: int = 1,
    existing_count: int = 0,
) -> list[Claim]:
    """Deterministically segment founder statements into structured Claim records."""
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+", text.strip())
        if len(s.strip()) >= 8
    ]
    claims: list[Claim] = []
    idx = existing_count
    for sent in sentences:
        metric = detect_metric(sent)
        norm_inr, unit, period = normalize_inr_from_text(sent)
        if metric == "general" and norm_inr is None:
            continue
        idx += 1
        digest = hashlib.sha256(f"{round_made}:{sent}".encode()).hexdigest()[:6]
        claims.append(
            Claim(
                id=f"C{idx}_{digest}",
                statement=sent[:950],
                metric=metric,
                normalized_annual_inr=norm_inr,
                unit=unit,
                period=period,
                status=ClaimStatus.UNVERIFIED,
                round_made=round_made,
            )
        )
    return claims
