"""Turn routing, domain relevance scoring, and hard orchestration caps."""

from __future__ import annotations

from dataclasses import dataclass

from pitchtrial.agents.personas import InvestorPersonaConfig
from pitchtrial.engine.models import InvestorStatus, ObjectionState, SessionPhase, SessionState


@dataclass(frozen=True)
class OrchestrationCaps:
    max_investors_per_turn: int = 3
    max_llm_calls_per_turn: int = 8
    max_tool_calls_per_investor: int = 1
    max_cross_talk_per_round: int = 2
    graph_recursion_limit: int = 25
    wall_clock_timeout_s: float = 30.0


_CANONICAL_ROLE_PRIORITY: dict[str, int] = {
    "fin_skeptic": 4,
    "market_detective": 3,
    "tech_skeptic": 2,
    "predatory_neg": 1,
}

_MESSAGE_DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "fin_skeptic": (
        "economic",
        "economics",
        "unit economics",
        "revenue",
        "mrr",
        "arr",
        "burn",
        "runway",
        "cac",
        "ltv",
        "margin",
        "gross margin",
        "profit",
        "ebitda",
        "pricing",
        "valuation",
        "payback",
        "financial",
        "cash",
        "lakh",
        "crore",
        "inr",
        "rupee",
        "break-even",
        "breakeven",
        "arpu",
    ),
    "tech_skeptic": (
        "architecture",
        "stack",
        "latency",
        "scale",
        "scalable",
        "scalability",
        "security",
        "encryption",
        "pii",
        "model",
        "llm",
        "inference",
        "quantiz",
        "api",
        "database",
        "repo",
        "repository",
        "github",
        "code",
        "cloud",
        "offline",
        "sync",
        "rag",
        "token",
        "infra",
        "technical",
        "backend",
        "server",
    ),
    "market_detective": (
        "market",
        "tam",
        "sam",
        "som",
        "competitor",
        "competition",
        "competitive",
        "moat",
        "pilot",
        "customer",
        "buyer",
        "churn",
        "retention",
        "distribution",
        "gtm",
        "go-to-market",
        "switch",
        "adoption",
        "sales",
        "clinic",
        "hospital",
        "enterprise",
        "segment",
        "wedge",
    ),
    "predatory_neg": (
        "offer",
        "counter",
        "equity",
        "dilution",
        "dilute",
        "term sheet",
        "terms",
        "liquidation",
        "tranche",
        "milestone",
        "royalty",
        "exclusive",
        "deal",
        "cap table",
        "board",
    ),
}


def _count_message_domain_hits(text: str, investor_id: str) -> int:
    lower = text.lower()
    keywords = _MESSAGE_DOMAIN_KEYWORDS.get(investor_id, ())
    return sum(1 for kw in keywords if kw in lower)


def route_investors_for_turn(
    state: SessionState,
    personas: dict[str, InvestorPersonaConfig],
    *,
    max_speakers: int = 3,
    founder_message: str = "",
) -> list[str]:
    """Select relevant participating investors from topic, claims, and objections."""
    participating = [
        iid
        for iid, inv in state.investors.items()
        if inv.status == InvestorStatus.PARTICIPATING and iid in personas
    ]
    if not participating:
        return []

    claim_metrics = {c.metric for c in state.claims.values() if c.metric}
    routing_text = founder_message
    lower_msg = founder_message.lower()
    if state.evidence and any(
        hint in lower_msg for hint in ("attach", "upload", "file", "doc", "sheet", "pdf")
    ):
        ev_summaries = " ".join(
            f"{e.source_reference} {e.summary}" for e in list(state.evidence.values())[-5:]
        )
        routing_text = f"{founder_message} {ev_summaries}"

    open_obj_counts: dict[str, int] = {}
    claim_overlaps: dict[str, int] = {}
    msg_hits: dict[str, int] = {}
    neg_bonuses: dict[str, int] = {}

    for iid in participating:
        inv = state.investors[iid]
        persona = personas[iid]
        open_obj_counts[iid] = sum(
            1
            for o in state.objections.values()
            if o.investor_id == iid and o.state in {ObjectionState.OPEN, ObjectionState.ADDRESSED}
        )
        claim_overlaps[iid] = sum(1 for d in persona.priority_domains if d in claim_metrics)
        msg_hits[iid] = _count_message_domain_hits(routing_text, iid)
        neg_bonuses[iid] = (
            2 if state.phase == SessionPhase.NEGOTIATION and inv.confidence >= 55 else 0
        )

    def score(iid: str) -> tuple[int, int, int, str]:
        inv = state.investors[iid]
        total = (
            open_obj_counts[iid] * 3
            + claim_overlaps[iid] * 2
            + msg_hits[iid] * 3
            + neg_bonuses[iid]
        )
        return (total, inv.confidence, _CANONICAL_ROLE_PRIORITY.get(iid, 0), iid)

    ranked = sorted(participating, key=score, reverse=True)
    matched_msg_investors = [iid for iid in ranked if msg_hits[iid] > 0]
    relevant = [
        iid
        for iid in ranked
        if msg_hits[iid] > 0
        or claim_overlaps[iid] > 0
        or open_obj_counts[iid] > 0
        or neg_bonuses[iid] > 0
    ]

    if state.phase == SessionPhase.OPENING_PITCH:
        if len(matched_msg_investors) == 1:
            return matched_msg_investors[:max_speakers]
        return ranked[:max_speakers]

    if matched_msg_investors or any(open_obj_counts.values()) or any(neg_bonuses.values()):
        return relevant[:max_speakers]

    return ranked[:max_speakers]
