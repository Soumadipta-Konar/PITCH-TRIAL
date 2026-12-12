"""Offline retrieval evaluation (Recall@K and Precision@K on curated fixtures)."""

from __future__ import annotations

from pathlib import Path

from pitchtrial.evidence import EvidenceStore, chunk_document

FIXTURE_QUERIES: list[dict[str, object]] = [
    {
        "query": "SwasthyaFlow MedBridge CarePulse competitors India clinics",
        "expected_sources": {"india_clinic_triage_landscape.md"},
    },
    {
        "query": "MRR annualized revenue reconciliation CAC LTV unit economics",
        "expected_sources": {"unit_economics_benchmarks.md"},
    },
    {
        "query": "rural clinic connectivity vernacular triage adoption",
        "expected_sources": {"india_clinic_triage_landscape.md"},
    },
    {
        "query": "signed pilot agreements bank-verified invoices",
        "expected_sources": {"unit_economics_benchmarks.md", "india_clinic_triage_landscape.md"},
    },
    {
        "query": "KreditSetu UdaanFin DPD delinquency NBFC co-lending gross disbursement",
        "expected_sources": {"fintech_lending_benchmarks.md"},
    },
    {
        "query": "FlowLedger KaryaOps Net Dollar Retention AI inference COGS gross margin",
        "expected_sources": {"saas_b2b_metrics.md"},
    },
    {
        "query": "thin LLM wrapper deterministic engine quantized RAM latency P95",
        "expected_sources": {"ai_infrastructure_due_diligence.md"},
    },
    {
        "query": "synchronous HTTP celery kafka ray static AST distributed scale",
        "expected_sources": {"ai_infrastructure_due_diligence.md"},
    },
]


def evaluate_retrieval(curated_dir: Path, k: int = 2) -> dict[str, float]:
    store = EvidenceStore(sqlite_path=":memory:", enable_qdrant=True)
    try:
        for md in sorted(curated_dir.glob("*.md")):
            if md.name.upper() == "SOURCES.MD":
                continue
            store.add_chunks(
                chunk_document(
                    filename=md.name,
                    content=md.read_bytes(),
                    scope_id="curated_global",
                    source_type="curated_public",
                )
            )

        recalls: list[float] = []
        precisions: list[float] = []
        for item in FIXTURE_QUERIES:
            query = str(item["query"])
            expected = set(item["expected_sources"])  # type: ignore[arg-type]
            hits = store.search(query, scope_id="eval-sess", include_curated=True, limit=k)
            retrieved_sources = {h.source_reference for h in hits}
            matched = len(retrieved_sources & expected)
            recalls.append(matched / len(expected))
            precisions.append(matched / max(1, len(retrieved_sources)))

        return {
            f"recall_at_{k}": round(sum(recalls) / len(recalls), 4),
            f"precision_at_{k}": round(sum(precisions) / len(precisions), 4),
            "queries": float(len(FIXTURE_QUERIES)),
        }
    finally:
        store.close()


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    metrics = evaluate_retrieval(root / "data" / "curated", k=2)
    print("RAG Eval Metrics:", metrics)
