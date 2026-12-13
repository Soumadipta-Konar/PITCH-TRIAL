"""Benchmark comparing flat RAG retrieval vs. Hybrid RAG + Multi-Hop Market Graph (Section 6.6)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from pitchtrial.evidence import EvidenceStore, chunk_document
from pitchtrial.graph.market_graph import MarketKnowledgeGraph


@dataclass(frozen=True)
class MultiHopCase:
    query: str
    required_terms: tuple[str, ...]
    description: str


MULTI_HOP_FIXTURES: tuple[MultiHopCase, ...] = (
    MultiHopCase(
        query="SwasthyaFlow competitor institutional backer cross-portfolio risk",
        required_terms=("Apex Digital Health Partners", "KaryaOps Cloud"),
        description="2-hop: SwasthyaFlow -> funded_by -> Apex -> also_invested_in -> KaryaOps Cloud",
    ),
    MultiHopCase(
        query="KreditSetu co-lending investor overlap with SaaS accounting peers",
        required_terms=("Indus Credit Capital", "FlowLedger SaaS"),
        description="2-hop: KreditSetu -> funded_by -> Indus Credit -> also_invested_in -> FlowLedger SaaS",
    ),
    MultiHopCase(
        query="MedBridge backer exposure to LLM inference COGS compression",
        required_terms=("Bharat Enterprise Ventures", "Inference COGS"),
        description="3-hop: MedBridge -> Bharat Enterprise -> KaryaOps Cloud -> inference COGS precedent",
    ),
)


def _matches_all(texts: list[str], required_terms: tuple[str, ...]) -> bool:
    combined = " ".join(texts).lower()
    return all(term.lower() in combined for term in required_terms)


def run_market_graph_benchmark(
    curated_dir: Path = Path("data/curated"),
) -> dict[str, object]:
    """Compare flat curated RAG against Hybrid RAG + MarketKnowledgeGraph on multi-hop fixtures."""
    started = time.perf_counter()
    store = EvidenceStore(sqlite_path=":memory:", enable_qdrant=False)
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

    graph = MarketKnowledgeGraph()
    flat_hits = 0
    hybrid_hits = 0
    details: list[dict[str, object]] = []

    for case in MULTI_HOP_FIXTURES:
        flat_passages = store.search(
            case.query, scope_id="curated_global", include_curated=True, limit=4
        )
        flat_ok = _matches_all([p.text for p in flat_passages], case.required_terms)
        if flat_ok:
            flat_hits += 1

        graph_paths = graph.query_multi_hop(case.query, max_hops=3, limit=4)
        hybrid_texts = [p.text for p in flat_passages] + [
            gp.summary for gp in graph_paths
        ]
        hybrid_ok = _matches_all(hybrid_texts, case.required_terms)
        if hybrid_ok:
            hybrid_hits += 1

        details.append(
            {
                "description": case.description,
                "flat_rag_resolved": flat_ok,
                "hybrid_graph_resolved": hybrid_ok,
                "graph_paths_returned": len(graph_paths),
            }
        )

    store.close()
    total = len(MULTI_HOP_FIXTURES)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return {
        "queries": total,
        "flat_rag_multi_hop_recall": flat_hits / total,
        "hybrid_rag_plus_graph_multi_hop_recall": hybrid_hits / total,
        "improvement_delta": (hybrid_hits - flat_hits) / total,
        "elapsed_ms": elapsed_ms,
        "details": details,
    }


if __name__ == "__main__":
    print(run_market_graph_benchmark())
