"""Deterministic contradiction detection over normalized founder claims."""

from __future__ import annotations

from dataclasses import dataclass

from pitchtrial.engine.models import Claim, ClaimStatus


@dataclass(frozen=True)
class DetectedContradiction:
    claim_id: str
    contradicting_claim_id: str
    metric: str
    reason: str


def detect_numeric_contradictions(
    claims: dict[str, Claim],
    *,
    tolerance_pct: int = 15,
) -> list[DetectedContradiction]:
    """Compare normalized annualized numeric claims sharing the same metric.

    Skips claims already marked CORRECTED_BY_FOUNDER so corrected figures do not
    re-trigger infinite contradictions.
    """
    active_numeric = [
        c
        for c in claims.values()
        if c.normalized_annual_inr is not None
        and c.metric in {"revenue", "cac", "ltv", "burn", "valuation"}
        and c.status != ClaimStatus.CORRECTED_BY_FOUNDER
    ]
    findings: list[DetectedContradiction] = []
    seen_pairs: set[tuple[str, str]] = set()

    for i, first in enumerate(active_numeric):
        for second in active_numeric[i + 1 :]:
            if first.metric != second.metric:
                continue
            if second.id in first.contradicts_claim_ids:
                continue
            assert first.normalized_annual_inr is not None
            assert second.normalized_annual_inr is not None
            a = first.normalized_annual_inr
            b = second.normalized_annual_inr
            hi = max(a, b)
            lo = min(a, b)
            if hi == 0:
                continue
            diff_pct = ((hi - lo) * 100) // hi
            if diff_pct > tolerance_pct:
                pair = (min(first.id, second.id), max(first.id, second.id))
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                findings.append(
                    DetectedContradiction(
                        claim_id=first.id,
                        contradicting_claim_id=second.id,
                        metric=first.metric or "numeric",
                        reason=(
                            f"Normalized annual {first.metric} mismatch: "
                            f"{first.id}={a:,} INR/yr ({first.period}) vs "
                            f"{second.id}={b:,} INR/yr ({second.period})."
                        ),
                    )
                )
    return findings
