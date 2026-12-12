"""Tests for INR claim normalization, contradiction detection, citations, and scoped retrieval."""

from __future__ import annotations

from pathlib import Path

import pytest

from pitchtrial.evidence import (
    EvidenceStore,
    UnsafeUploadError,
    chunk_document,
    detect_numeric_contradictions,
    extract_claims_from_text,
    normalize_inr_from_text,
    validate_citations,
)


def test_inr_normalization_and_section_6_5_contradiction_fixture() -> None:
    amt_mo, unit_mo, per_mo = normalize_inr_from_text("Our monthly revenue is ₹5 lakh right now.")
    assert amt_mo == 6_000_000
    assert unit_mo == "lakh"
    assert per_mo == "monthly"

    amt_yr, unit_yr, per_yr = normalize_inr_from_text("We earned ₹20 lakh this year total.")
    assert amt_yr == 2_000_000
    assert unit_yr == "lakh"
    assert per_yr == "annual"

    claims_list = extract_claims_from_text(
        "Our monthly revenue is ₹5 lakh. Also we earned ₹20 lakh this year.",
        round_made=1,
    )
    assert len(claims_list) == 2
    claims_map = {c.id: c for c in claims_list}
    contradictions = detect_numeric_contradictions(claims_map)
    assert len(contradictions) == 1
    assert contradictions[0].metric == "revenue"
    assert "6,000,000" in contradictions[0].reason
    assert "2,000,000" in contradictions[0].reason


def test_ingestion_security_and_cross_session_isolation(tmp_path: Path) -> None:
    with pytest.raises(UnsafeUploadError):
        chunk_document(filename="malware.exe", content=b"MZ", scope_id="sess-a")

    with pytest.raises(UnsafeUploadError):
        chunk_document(
            filename="huge.txt",
            content=b"a" * (5 * 1024 * 1024 + 10),
            scope_id="sess-a",
        )

    store = EvidenceStore(sqlite_path=tmp_path / "ev.db", enable_qdrant=True)
    try:
        chunks_a = chunk_document(
            filename="alpha_bank.txt",
            content=b"AlphaClinic FY26 bank receipts verified at INR 20 lakh.",
            scope_id="sess-a",
        )
        chunks_b = chunk_document(
            filename="secret_beta.txt",
            content=b"BetaCorp confidential merger term sheet INR 99 crore.",
            scope_id="sess-b",
        )
        store.add_chunks(chunks_a)
        store.add_chunks(chunks_b)

        hits_a = store.search(
            "BetaCorp confidential merger", scope_id="sess-a", include_curated=False
        )
        assert hits_a == []

        hits_b = store.search(
            "BetaCorp confidential merger", scope_id="sess-b", include_curated=False
        )
        assert len(hits_b) == 1
        assert hits_b[0].scope_id == "sess-b"
    finally:
        store.close()


def test_citation_validator_rejects_fabricated_ids_and_bad_quotes(tmp_path: Path) -> None:
    store = EvidenceStore(sqlite_path=tmp_path / "cit.db", enable_qdrant=False)
    try:
        chunks = chunk_document(
            filename="clinic_pilot.md",
            content=b"Signed pilot agreement with JanSeva Clinic for offline triage.",
            scope_id="sess-1",
        )
        stored = store.add_chunks(chunks)
        eid = stored[0].evidence_id
        passages = store.get_scope_passages("sess-1", include_curated=False)

        ok = validate_citations(
            [eid],
            passages,
            scope_id="sess-1",
            quoted_spans={eid: "JanSeva Clinic for offline triage"},
        )
        assert ok.valid_ids == (eid,)
        assert ok.rejected_ids == ()

        bad = validate_citations(
            [eid, "E_FAKE_999"],
            passages,
            scope_id="sess-1",
            quoted_spans={eid: "100 million USD revenue guaranteed"},
        )
        assert bad.valid_ids == ()
        assert set(bad.rejected_ids) == {eid, "E_FAKE_999"}
        assert all("citation_rejected" in r for r in bad.rejection_reasons)
    finally:
        store.close()


def test_curated_fixture_retrieval_recall_and_precision(tmp_path: Path) -> None:
    store = EvidenceStore(sqlite_path=tmp_path / "rag.db", enable_qdrant=True)
    try:
        curated = Path(__file__).resolve().parents[3] / "data" / "curated"
        for md in sorted(curated.glob("*.md")):
            if md.name.upper() == "SOURCES.MD":
                continue
            store.add_chunks(
                chunk_document(
                    filename=md.name,
                    content=md.read_bytes(),
                    scope_id="curated_global",
                )
            )
        hits = store.search(
            "SwasthyaFlow MedBridge triage competitors offline clinics",
            scope_id="sess-test",
            include_curated=True,
            limit=3,
        )
        assert hits
        assert any("SwasthyaFlow" in h.text for h in hits)

        fin_hits = store.search(
            "KreditSetu NBFC DPD delinquency co-lending disbursement",
            scope_id="sess-test",
            include_curated=True,
            limit=2,
        )
        assert fin_hits
        assert any(h.source_reference == "fintech_lending_benchmarks.md" for h in fin_hits)

        saas_hits = store.search(
            "FlowLedger KaryaOps Net Dollar Retention AI inference COGS",
            scope_id="sess-test",
            include_curated=True,
            limit=2,
        )
        assert saas_hits
        assert any(h.source_reference == "saas_b2b_metrics.md" for h in saas_hits)
    finally:
        store.close()


def test_quarterly_normalization_crore_vs_lakh_and_multi_vertical_isolation(
    tmp_path: Path,
) -> None:
    q_amt, q_unit, q_period = normalize_inr_from_text("Our quarterly revenue is ₹15 lakh.")
    assert q_amt == 6_000_000
    assert q_unit == "lakh"
    assert q_period == "quarterly"

    # 1.2 Cr/yr (12,000,000) vs ₹10L/qtr (4,000,000 annualized) -> contradiction
    claims = {
        c.id: c
        for c in extract_claims_from_text(
            "Annual revenue is ₹1.2 crore this year. Our quarterly revenue is ₹10 lakh/qtr."
        )
    }
    contradictions = detect_numeric_contradictions(claims)
    assert len(contradictions) == 1
    assert contradictions[0].metric == "revenue"

    store = EvidenceStore(sqlite_path=tmp_path / "iso.db", enable_qdrant=True)
    try:
        store.add_chunks(
            chunk_document(
                filename="fintech_pilot.txt",
                content=b"KreditSetu private LSP borrower escrow audit 90+ DPD 1.8%.",
                scope_id="sess-fintech",
            )
        )
        store.add_chunks(
            chunk_document(
                filename="saas_renewal.txt",
                content=b"FlowLedger enterprise SOC2 cohort NDR 118% contract addendum.",
                scope_id="sess-saas",
            )
        )
        cross_saas = store.search(
            "KreditSetu 90+ DPD escrow audit", scope_id="sess-saas", include_curated=False
        )
        assert all(
            h.scope_id == "sess-saas" and h.source_reference != "fintech_pilot.txt"
            for h in cross_saas
        )
        cross_fin = store.search(
            "FlowLedger enterprise SOC2 cohort NDR",
            scope_id="sess-fintech",
            include_curated=False,
        )
        assert all(
            h.scope_id == "sess-fintech" and h.source_reference != "saas_renewal.txt"
            for h in cross_fin
        )
        fin_scoped = store.search(
            "90+ DPD escrow audit", scope_id="sess-fintech", include_curated=False
        )
        assert len(fin_scoped) == 1 and fin_scoped[0].scope_id == "sess-fintech"
        saas_scoped = store.search(
            "enterprise SOC2 cohort NDR", scope_id="sess-saas", include_curated=False
        )
        assert len(saas_scoped) == 1 and saas_scoped[0].scope_id == "sess-saas"
    finally:
        store.close()
