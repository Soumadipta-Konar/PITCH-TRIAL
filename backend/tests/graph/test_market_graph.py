"""Unit, API, and benchmark verification tests for MarketKnowledgeGraph (Stage 06 / v3)."""

from __future__ import annotations

from pathlib import Path

from evals.eval_market_graph import run_market_graph_benchmark
from fastapi.testclient import TestClient

from pitchtrial.api.app import create_app
from pitchtrial.config import Settings
from pitchtrial.evidence import EvidenceStore, validate_citations
from pitchtrial.graph.market_graph import MarketKnowledgeGraph


def test_market_graph_resolves_multi_hop_queries_and_passes_citations() -> None:
    graph = MarketKnowledgeGraph()
    paths = graph.query_multi_hop("SwasthyaFlow clinic triage investor cross-portfolio", max_hops=3)
    assert paths
    assert any(
        "Apex Digital Health Partners" in p.summary and "KaryaOps Cloud" in p.summary for p in paths
    )
    for path in paths:
        assert path.reliability_class == "graph_inference"
        assert "[Graph Inference" in path.summary

    # Materialize into EvidenceStore and verify strict citation resolver accepts valid quotes.
    store = EvidenceStore(sqlite_path=":memory:", enable_qdrant=False)
    try:
        chunks = [p.to_chunk(scope_id="curated_global") for p in paths]
        store.add_chunks(chunks)
        passages = store.get_scope_passages("sess_demo", include_curated=True)
        first = paths[0]
        res = validate_citations(
            [first.evidence_id],
            passages,
            scope_id="sess_demo",
            quoted_spans={first.evidence_id: first.node_labels[-1]},
        )
        assert res.valid_ids == (first.evidence_id,)
        assert res.rejected_ids == ()
    finally:
        store.close()


def test_market_graph_demonstrates_measurable_improvement_over_flat_rag() -> None:
    report = run_market_graph_benchmark()
    assert float(report["hybrid_rag_plus_graph_multi_hop_recall"]) == 1.0
    assert float(report["flat_rag_multi_hop_recall"]) < float(
        report["hybrid_rag_plus_graph_multi_hop_recall"]
    )
    assert float(report["improvement_delta"]) > 0.0


def test_market_graph_api_enforces_ownership_and_returns_paths(tmp_path: Path) -> None:
    settings = Settings(
        pitchtrial_offline_mode=True,
        pitchtrial_sqlite_path=tmp_path / "sessions.db",
        pitchtrial_checkpoint_db_path=tmp_path / "checkpoints.db",
        pitchtrial_trace_path=tmp_path / "traces.jsonl",
    )
    app = create_app(settings=settings, enable_qdrant=False)
    client = TestClient(app)

    created = client.post(
        "/api/sessions",
        json={
            "startup_name": "Aarogya Relay (Fictional)",
            "summary": "Vernacular offline-first rural clinic triage assistant.",
            "funding_ask_inr": 15_000_000,
            "equity_offered_bps": 800,
            "stage": "seed",
        },
    )
    assert created.status_code == 201
    sid = created.json()["session_id"]
    token = created.json()["session_token"]

    # Unauthorized request without or with wrong token must fail.
    unauth = client.get(f"/api/sessions/{sid}/market-graph")
    assert unauth.status_code in {401, 403}
    wrong = client.get(
        f"/api/sessions/{sid}/market-graph",
        headers={"X-Session-Token": "wrong-token"},
    )
    assert wrong.status_code == 403

    res = client.get(
        f"/api/sessions/{sid}/market-graph",
        headers={"X-Session-Token": token},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["session_id"] == sid
    assert body["node_count"] >= 15
    assert len(body["paths"]) >= 1
    assert body["paths"][0]["reliability_class"] == "graph_inference"
