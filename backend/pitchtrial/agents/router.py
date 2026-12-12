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


def route_investors_for_turn(
    state: SessionState,
    personas: dict[str, InvestorPersonaConfig],
    *,
    max_speakers: int = 3,
) -> list[str]:
    """Select which participating investors act this turn based on state & priority domains."""
    participating = [
        iid
        for iid, inv in state.investors.items()
        if inv.status == InvestorStatus.PARTICIPATING and iid in personas
    ]
    if not participating:
        return []

    claim_metrics = {c.metric for c in state.claims.values() if c.metric}

    def score(iid: str) -> tuple[int, int, str]:
        inv = state.investors[iid]
        persona = personas[iid]
        open_obj_count = sum(
            1
            for o in state.objections.values()
            if o.investor_id == iid and o.state in {ObjectionState.OPEN, ObjectionState.ADDRESSED}
        )
        domain_overlap = sum(1 for d in persona.priority_domains if d in claim_metrics)
        neg_bonus = 2 if state.phase == SessionPhase.NEGOTIATION and inv.confidence >= 55 else 0
        return (open_obj_count * 3 + domain_overlap * 2 + neg_bonus, inv.confidence, iid)

    ranked = sorted(participating, key=score, reverse=True)
    return ranked[:max_speakers]
