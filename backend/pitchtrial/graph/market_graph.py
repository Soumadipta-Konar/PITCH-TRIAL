"""Zero-cost multi-hop Market Knowledge Graph for PitchTrial (fictional curated fixtures)."""

from __future__ import annotations

import hashlib
import re
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from pitchtrial.engine.models import Evidence, ReliabilityClass
from pitchtrial.evidence.citations import StoredPassage
from pitchtrial.evidence.ingest import DocumentChunk

NodeKind = Literal["startup", "investor_firm", "segment", "regulation", "risk_precedent"]
EdgeRelation = Literal[
    "competes_in",
    "funded_by",
    "also_invested_in",
    "subject_to",
    "precedent_for",
]

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


@dataclass(frozen=True)
class GraphNode:
    node_id: str
    kind: NodeKind
    label: str
    summary: str
    keywords: tuple[str, ...]
    source_reference: str
    fictional: bool = True


@dataclass(frozen=True)
class GraphEdge:
    source_id: str
    relation: EdgeRelation
    target_id: str
    rationale: str
    source_reference: str


@dataclass(frozen=True)
class MultiHopPath:
    """Bounded 2-to-4 hop traversal result formatted with strict provenance."""

    path_id: str
    evidence_id: str
    query_match_score: float
    node_ids: tuple[str, ...]
    node_labels: tuple[str, ...]
    relations: tuple[str, ...]
    summary: str
    source_reference: str
    reliability_class: Literal["graph_inference"] = "graph_inference"

    def to_chunk(self, *, scope_id: str = "curated_global") -> DocumentChunk:
        """Materialize this path as a verifiable DocumentChunk with Evidence metadata."""
        locator = f"multi-hop:{' -> '.join(self.node_ids)}"
        prov = hashlib.sha256(f"{scope_id}:{locator}:{self.summary}".encode()).hexdigest()
        passage = StoredPassage(
            evidence_id=self.evidence_id,
            scope_id=scope_id,
            source_reference=self.source_reference,
            excerpt_locator=locator,
            text=self.summary,
            provenance_hash=prov,
            reliability_class=self.reliability_class,
        )
        evidence = Evidence(
            id=self.evidence_id,
            source_type="curated_public",
            source_reference=self.source_reference,
            excerpt_locator=locator[:200],
            retrieval_timestamp=datetime.now(UTC).isoformat(),
            provenance_hash=prov,
            reliability_class=ReliabilityClass.CURATED_PUBLIC,
            summary=self.summary[:1000],
        )
        return DocumentChunk(evidence=evidence, passage=passage)

    def to_dict(self) -> dict[str, object]:
        return {
            "path_id": self.path_id,
            "evidence_id": self.evidence_id,
            "score": round(self.query_match_score, 3),
            "nodes": [
                {"id": nid, "label": lbl}
                for nid, lbl in zip(self.node_ids, self.node_labels, strict=True)
            ],
            "relations": list(self.relations),
            "summary": self.summary,
            "source_reference": self.source_reference,
            "reliability_class": self.reliability_class,
        }


def _curated_nodes() -> tuple[GraphNode, ...]:
    """Fictional market graph nodes grounded in data/curated/ benchmark fixtures."""
    return (
        GraphNode(
            node_id="seg:clinic_triage",
            kind="segment",
            label="Indian Clinic AI Triage",
            summary=(
                "Primary and Tier-2/3 outpatient triage automation across rural & semi-urban India."
            ),
            keywords=(
                "clinic",
                "triage",
                "aarogya",
                "rural",
                "healthcare",
                "doctor",
                "asha",
                "phc",
                "vernacular",
            ),
            source_reference="data/curated/india_clinic_triage_landscape.md",
        ),
        GraphNode(
            node_id="co:swasthyaflow",
            kind="startup",
            label="SwasthyaFlow (Fictional)",
            summary=(
                "Urban cloud-first clinical intake startup requiring continuous 4G broadband "
                "and English forms."
            ),
            keywords=("swasthyaflow", "swasthya", "urban", "4g", "broadband", "clinic"),
            source_reference="data/curated/india_clinic_triage_landscape.md",
        ),
        GraphNode(
            node_id="co:medbridge",
            kind="startup",
            label="MedBridge Assist (Fictional)",
            summary=(
                "Cloud EHR & symptom-triage SaaS serving metro multi-specialty hospital chains."
            ),
            keywords=("medbridge", "ehr", "hospital", "triage", "saas"),
            source_reference="data/curated/india_clinic_triage_landscape.md",
        ),
        GraphNode(
            node_id="vc:apex_health",
            kind="investor_firm",
            label="Apex Digital Health Partners (Fictional)",
            summary=(
                "Early-stage health-tech syndicate backing SwasthyaFlow with category conflict "
                "sensitivity."
            ),
            keywords=("apex", "investor", "syndicate", "backer", "funded", "conflict"),
            source_reference="data/curated/SOURCES.md",
        ),
        GraphNode(
            node_id="vc:bharat_saas",
            kind="investor_firm",
            label="Bharat Enterprise Ventures (Fictional)",
            summary=(
                "B2B & clinical SaaS fund scrutinizing gross margin vs. inference cost and "
                "procurement cycles."
            ),
            keywords=("bharat", "enterprise", "ventures", "investor", "backer", "funded"),
            source_reference="data/curated/SOURCES.md",
        ),
        GraphNode(
            node_id="reg:abdm_clinic",
            kind="regulation",
            label="Clinical Data & Offline Audit Gate (Simulated)",
            summary=(
                "Clinic triage workflows require verifiable paid pilot collections and "
                "intermittent-connectivity resilience."
            ),
            keywords=("abdm", "pilot", "clinic", "connectivity", "offline", "compliance", "audit"),
            source_reference="data/curated/india_clinic_triage_landscape.md",
        ),
        GraphNode(
            node_id="risk:procurement_stall",
            kind="risk_precedent",
            label="180-Day Enterprise & Clinic Procurement Stall (Precedent)",
            summary=(
                "Portfolio companies without upfront signed pilot collections stalled 4-6 months "
                "before first revenue."
            ),
            keywords=(
                "procurement",
                "enterprise",
                "delay",
                "revenue",
                "pilot",
                "stall",
                "hospital",
            ),
            source_reference="data/curated/unit_economics_benchmarks.md",
        ),
        GraphNode(
            node_id="seg:msme_lending",
            kind="segment",
            label="FinTech MSME & Invoice Lending",
            summary="Working-capital & GST-flow underwriting for Indian MSMEs.",
            keywords=(
                "fintech",
                "msme",
                "lending",
                "credit",
                "loan",
                "dpd",
                "nbfc",
                "gst",
                "invoice",
            ),
            source_reference="data/curated/fintech_lending_benchmarks.md",
        ),
        GraphNode(
            node_id="co:kreditsetu",
            kind="startup",
            label="KreditSetu (Fictional)",
            summary="MSME invoice-discounting lender competing on GST-flow turnaround time.",
            keywords=("kreditsetu", "kredit", "invoice", "msme", "lending"),
            source_reference="data/curated/fintech_lending_benchmarks.md",
        ),
        GraphNode(
            node_id="co:udaanfin",
            kind="startup",
            label="UdaanFin (Fictional)",
            summary="LSP credit distributor monitored on net take-rate vs. gross disbursement.",
            keywords=("udaanfin", "lsp", "disbursement", "fintech", "credit"),
            source_reference="data/curated/fintech_lending_benchmarks.md",
        ),
        GraphNode(
            node_id="vc:indus_credit",
            kind="investor_firm",
            label="Indus Credit Capital (Fictional)",
            summary="Credit-focused VC auditing 90+ DPD vintage cohorts and NBFC partner treaties.",
            keywords=("indus", "credit", "capital", "backer", "funded", "investor"),
            source_reference="data/curated/fintech_lending_benchmarks.md",
        ),
        GraphNode(
            node_id="reg:nbfc_lsp",
            kind="regulation",
            label="NBFC & LSP Co-Lending Scope (Simulated)",
            summary=(
                "Direct underwriting claims require executed NBFC partner contracts and "
                "audited vintage cohorts."
            ),
            keywords=("nbfc", "lsp", "underwriting", "license", "regulatory", "co-lending"),
            source_reference="data/curated/fintech_lending_benchmarks.md",
        ),
        GraphNode(
            node_id="risk:dpd_masking",
            kind="risk_precedent",
            label="Disbursement Inflation vs. 90+ DPD Precedent",
            summary=(
                "Portfolio startups mixing gross loan book with net take-rate saw confidence "
                "collapses during diligence."
            ),
            keywords=("dpd", "delinquency", "take-rate", "disbursement", "cohort", "write-off"),
            source_reference="data/curated/fintech_lending_benchmarks.md",
        ),
        GraphNode(
            node_id="seg:b2b_ai_saas",
            kind="segment",
            label="B2B Vertical AI SaaS",
            summary=(
                "Enterprise workflow SaaS evaluated on Net Dollar Retention and "
                "inference-adjusted gross margin."
            ),
            keywords=(
                "saas",
                "b2b",
                "ndr",
                "arr",
                "retention",
                "gross",
                "margin",
                "inference",
                "cogs",
            ),
            source_reference="data/curated/saas_b2b_metrics.md",
        ),
        GraphNode(
            node_id="co:karyaops",
            kind="startup",
            label="KaryaOps Cloud (Fictional)",
            summary=(
                "B2B automation SaaS whose inference API costs compressed software gross margins."
            ),
            keywords=("karyaops", "karya", "workflow", "automation", "saas"),
            source_reference="data/curated/saas_b2b_metrics.md",
        ),
        GraphNode(
            node_id="co:flowledger",
            kind="startup",
            label="FlowLedger SaaS (Fictional)",
            summary=(
                "Financial close automation SaaS audited on quarterly ARR vs. annualized "
                "MRR claims."
            ),
            keywords=("flowledger", "ledger", "arr", "saas", "financial"),
            source_reference="data/curated/saas_b2b_metrics.md",
        ),
        GraphNode(
            node_id="risk:inference_cogs",
            kind="risk_precedent",
            label="LLM Inference COGS Margin Compression Precedent",
            summary=(
                "Unbounded third-party LLM inference pushed SaaS gross margins below 60% "
                "unless token budgets were capped."
            ),
            keywords=("inference", "cogs", "token", "margin", "llm", "wrapper", "compression"),
            source_reference="data/curated/ai_infrastructure_due_diligence.md",
        ),
    )


def _curated_edges() -> tuple[GraphEdge, ...]:
    return (
        GraphEdge(
            "co:swasthyaflow",
            "competes_in",
            "seg:clinic_triage",
            "Active urban cloud clinic triage competitor.",
            "data/curated/india_clinic_triage_landscape.md",
        ),
        GraphEdge(
            "co:medbridge",
            "competes_in",
            "seg:clinic_triage",
            "Active metro EHR & symptom triage competitor.",
            "data/curated/india_clinic_triage_landscape.md",
        ),
        GraphEdge(
            "co:swasthyaflow",
            "funded_by",
            "vc:apex_health",
            "Apex Digital Health Partners led SwasthyaFlow seed round (fictional).",
            "data/curated/SOURCES.md",
        ),
        GraphEdge(
            "vc:apex_health",
            "also_invested_in",
            "co:karyaops",
            "Apex Digital Health Partners co-invested in KaryaOps Cloud (fictional).",
            "data/curated/SOURCES.md",
        ),
        GraphEdge(
            "co:karyaops",
            "precedent_for",
            "risk:procurement_stall",
            "KaryaOps experienced 180-day enterprise cycle slippage without signed paid pilots.",
            "data/curated/unit_economics_benchmarks.md",
        ),
        GraphEdge(
            "seg:clinic_triage",
            "subject_to",
            "reg:abdm_clinic",
            (
                "Rural/Tier-3 clinic deployments require intermittent connectivity & "
                "signed pilot validation."
            ),
            "data/curated/india_clinic_triage_landscape.md",
        ),
        GraphEdge(
            "reg:abdm_clinic",
            "precedent_for",
            "risk:procurement_stall",
            "Unverified clinic deployment counts stall institutional procurement diligence.",
            "data/curated/india_clinic_triage_landscape.md",
        ),
        GraphEdge(
            "co:medbridge",
            "funded_by",
            "vc:bharat_saas",
            "Bharat Enterprise Ventures backs MedBridge Assist (fictional).",
            "data/curated/SOURCES.md",
        ),
        GraphEdge(
            "vc:bharat_saas",
            "also_invested_in",
            "co:karyaops",
            "Bharat Enterprise Ventures also backs KaryaOps Cloud in Vertical AI SaaS.",
            "data/curated/saas_b2b_metrics.md",
        ),
        GraphEdge(
            "co:karyaops",
            "competes_in",
            "seg:b2b_ai_saas",
            "KaryaOps competes in B2B Vertical AI SaaS.",
            "data/curated/saas_b2b_metrics.md",
        ),
        GraphEdge(
            "co:flowledger",
            "competes_in",
            "seg:b2b_ai_saas",
            "FlowLedger competes in B2B Vertical AI SaaS.",
            "data/curated/saas_b2b_metrics.md",
        ),
        GraphEdge(
            "co:karyaops",
            "precedent_for",
            "risk:inference_cogs",
            (
                "Heavy token calls compressed B2B AI gross margins without deterministic "
                "engine boundaries."
            ),
            "data/curated/ai_infrastructure_due_diligence.md",
        ),
        GraphEdge(
            "co:kreditsetu",
            "competes_in",
            "seg:msme_lending",
            "KreditSetu competes in FinTech MSME & Invoice Lending.",
            "data/curated/fintech_lending_benchmarks.md",
        ),
        GraphEdge(
            "co:udaanfin",
            "competes_in",
            "seg:msme_lending",
            "UdaanFin competes in FinTech MSME & Invoice Lending.",
            "data/curated/fintech_lending_benchmarks.md",
        ),
        GraphEdge(
            "co:kreditsetu",
            "funded_by",
            "vc:indus_credit",
            "Indus Credit Capital backs KreditSetu (fictional).",
            "data/curated/fintech_lending_benchmarks.md",
        ),
        GraphEdge(
            "vc:indus_credit",
            "also_invested_in",
            "co:flowledger",
            "Indus Credit Capital co-invested in FlowLedger SaaS (fictional).",
            "data/curated/saas_b2b_metrics.md",
        ),
        GraphEdge(
            "seg:msme_lending",
            "subject_to",
            "reg:nbfc_lsp",
            "MSME co-lending models depend on executed NBFC/LSP agreements.",
            "data/curated/fintech_lending_benchmarks.md",
        ),
        GraphEdge(
            "reg:nbfc_lsp",
            "precedent_for",
            "risk:dpd_masking",
            "LSP startups separating net take-rate from disbursement avoid DPD cohort distortions.",
            "data/curated/fintech_lending_benchmarks.md",
        ),
    )


class MarketKnowledgeGraph:
    """In-memory multi-hop market diligence graph over curated fictional fixtures."""

    def __init__(self) -> None:
        self._nodes: dict[str, GraphNode] = {n.node_id: n for n in _curated_nodes()}
        self._edges: list[GraphEdge] = list(_curated_edges())
        self._adj: dict[str, list[GraphEdge]] = {}
        self._rev_adj: dict[str, list[GraphEdge]] = {}
        for edge in self._edges:
            self._adj.setdefault(edge.source_id, []).append(edge)
            self._rev_adj.setdefault(edge.target_id, []).append(edge)

    @property
    def nodes(self) -> dict[str, GraphNode]:
        return dict(self._nodes)

    @property
    def edges(self) -> tuple[GraphEdge, ...]:
        return tuple(self._edges)

    def _score_seed_nodes(self, query_tokens: set[str]) -> list[tuple[float, GraphNode]]:
        scored: list[tuple[float, GraphNode]] = []
        if not query_tokens:
            return scored
        for node in self._nodes.values():
            node_tokens = set(node.keywords) | set(_TOKEN_RE.findall(node.label.lower()))
            overlap = len(query_tokens & node_tokens)
            if overlap > 0:
                score = overlap + (0.4 if node.kind in {"startup", "investor_firm"} else 0.2)
                scored.append((score, node))
        scored.sort(key=lambda item: item[0], reverse=True)
        return scored

    def query_multi_hop(
        self,
        query: str,
        *,
        max_hops: int = 3,
        limit: int = 4,
    ) -> list[MultiHopPath]:
        """Run bounded 2-to-4 hop graph traversal starting from query-matched entity seeds."""
        bounded_hops = max(2, min(4, max_hops))
        query_tokens = set(_TOKEN_RE.findall(query.lower()))
        seeds = self._score_seed_nodes(query_tokens)[:4]
        if not seeds:
            return []

        candidates: list[MultiHopPath] = []
        seen_signatures: set[tuple[str, ...]] = set()

        for seed_score, seed in seeds:
            # BFS states: (current_node_id, node_path, relation_path, last_source_ref)
            queue: deque[tuple[str, list[str], list[str], str]] = deque(
                [(seed.node_id, [seed.node_id], [], seed.source_reference)]
            )
            while queue:
                curr_id, node_path, rel_path, src_ref = queue.popleft()
                if len(rel_path) >= 2:
                    # Prefer paths ending on an investor, cross-invested company, or precedent.
                    end_node = self._nodes[curr_id]
                    sig = tuple(node_path)
                    if sig not in seen_signatures and end_node.kind in {
                        "investor_firm",
                        "risk_precedent",
                        "startup",
                        "regulation",
                    }:
                        seen_signatures.add(sig)
                        labels = tuple(self._nodes[nid].label for nid in node_path)
                        hops_readable = (
                            " -> ".join(
                                f"{labels[idx]} [{rel}]" for idx, rel in enumerate(rel_path)
                            )
                            + f" -> {labels[-1]}"
                        )
                        summary = (
                            f"[Graph Inference - Simulated Market Fixture] Multi-hop market chain: "
                            f"{hops_readable}. Context: {end_node.summary}"
                        )
                        digest = hashlib.sha256(
                            sig[0].encode() + "|".join(sig).encode()
                        ).hexdigest()
                        path_id = f"mkg_path_{digest[:10]}"
                        evidence_id = f"ev_mkg_{digest[:10]}"
                        bonus = (
                            0.6
                            if "also_invested_in" in rel_path or "precedent_for" in rel_path
                            else 0.0
                        )
                        candidates.append(
                            MultiHopPath(
                                path_id=path_id,
                                evidence_id=evidence_id,
                                query_match_score=seed_score + bonus + 0.1 * len(rel_path),
                                node_ids=sig,
                                node_labels=labels,
                                relations=tuple(rel_path),
                                summary=summary,
                                source_reference=src_ref,
                            )
                        )
                if len(rel_path) >= bounded_hops:
                    continue

                # Traverse outgoing edges and selected structural incoming competitor links.
                next_steps: list[tuple[str, str, str]] = [
                    (e.target_id, e.relation, e.source_reference)
                    for e in self._adj.get(curr_id, [])
                ]
                for rev in self._rev_adj.get(curr_id, []):
                    if rev.relation in {"competes_in", "also_invested_in"}:
                        next_steps.append(
                            (rev.source_id, f"shared_{rev.relation}", rev.source_reference)
                        )

                for nxt_id, rel, ref in next_steps:
                    if nxt_id not in node_path:
                        queue.append((nxt_id, [*node_path, nxt_id], [*rel_path, rel], ref))

        candidates.sort(key=lambda item: item.query_match_score, reverse=True)
        return candidates[:limit]
