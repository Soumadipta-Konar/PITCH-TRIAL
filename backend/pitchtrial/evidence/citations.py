"""Strict citation resolver preventing fabricated evidence IDs or quotes."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class StoredPassage:
    evidence_id: str
    scope_id: str
    source_reference: str
    excerpt_locator: str
    text: str
    provenance_hash: str
    reliability_class: str


@dataclass(frozen=True)
class CitationValidationResult:
    valid_ids: tuple[str, ...]
    rejected_ids: tuple[str, ...]
    rejection_reasons: tuple[str, ...]


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def validate_citations(
    cited_ids: tuple[str, ...] | list[str],
    passages_by_id: dict[str, StoredPassage],
    *,
    scope_id: str | None = None,
    quoted_spans: dict[str, str] | None = None,
) -> CitationValidationResult:
    """Resolve cited IDs against stored passages within the permitted scope."""
    valid: list[str] = []
    rejected: list[str] = []
    reasons: list[str] = []

    for cid in cited_ids:
        passage = passages_by_id.get(cid)
        if passage is None:
            rejected.append(cid)
            reasons.append(f"citation_rejected: '{cid}' does not exist in stored passages.")
            continue
        if scope_id is not None and passage.scope_id not in {scope_id, "curated_global"}:
            rejected.append(cid)
            reasons.append(f"citation_rejected: '{cid}' is outside session scope '{scope_id}'.")
            continue
        if quoted_spans and cid in quoted_spans:
            quote = _normalize_ws(quoted_spans[cid])
            if quote and quote not in _normalize_ws(passage.text):
                rejected.append(cid)
                reasons.append(
                    f"citation_rejected: quoted span for '{cid}' not found in stored text."
                )
                continue
        if cid not in valid:
            valid.append(cid)

    return CitationValidationResult(
        valid_ids=tuple(valid),
        rejected_ids=tuple(rejected),
        rejection_reasons=tuple(reasons),
    )
