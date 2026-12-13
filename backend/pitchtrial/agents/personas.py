"""Investor persona configuration loader and strict public/debrief serializers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from pitchtrial.engine.models import InvestorState, Offer, SessionPhase, SessionState


class PolicyRules(BaseModel):
    model_config = ConfigDict(frozen=True)

    rewards: tuple[str, ...] = Field(default=())
    penalizes: tuple[str, ...] = Field(default=())
    default_equity_bps: int = Field(default=1000, ge=1, le=9999)
    default_ticket_ratio_of_budget: float = Field(default=0.7, gt=0.0, le=1.0)


class InvestorPersonaConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    role: str = Field(min_length=1)
    public_persona: str = Field(min_length=1)
    budget_total_inr: int = Field(gt=0)
    risk_tolerance: str = Field(default="moderate")
    optional_feature_flag: str | None = Field(default=None)
    priority_domains: tuple[str, ...] = Field(default=())
    permitted_actions: tuple[str, ...] = Field(default=())
    private_objectives: dict[str, Any] = Field(default_factory=dict)
    policy_rules: PolicyRules = Field(default_factory=PolicyRules)

    def to_investor_state(self, initial_confidence: int = 35) -> InvestorState:
        return InvestorState(
            id=self.id,
            name=self.name,
            role=self.role,
            public_persona=self.public_persona.strip(),
            private_objectives=dict(self.private_objectives),
            budget_total_inr=self.budget_total_inr,
            budget_remaining_inr=self.budget_total_inr,
            risk_tolerance=self.risk_tolerance,
            confidence=initial_confidence,
        )


def load_investor_personas(
    config_dir: Path | str = Path("config/investors"),
    *,
    include_predatory: bool = False,
) -> dict[str, InvestorPersonaConfig]:
    """Load investor policy definitions from YAML."""
    directory = Path(config_dir)
    personas: dict[str, InvestorPersonaConfig] = {}
    for yaml_path in sorted(directory.glob("*.yaml")):
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        persona = InvestorPersonaConfig.model_validate(raw)
        if persona.optional_feature_flag == "enable_predatory_negotiator" and not include_predatory:
            continue
        personas[persona.id] = persona
    return personas


def serialize_public_offer(offer: Offer) -> dict[str, Any]:
    return {
        "id": offer.id,
        "investor_ids": list(offer.investor_ids),
        "contributions": [c.model_dump() for c in offer.contributions],
        "amount_inr": offer.amount_inr,
        "equity_bps": offer.equity_bps,
        "implied_post_money_valuation_inr": offer.implied_post_money_valuation_inr,
        "conditions": list(offer.conditions),
        "status": str(offer.status),
        "created_round": offer.created_round,
        "expires_after_round": offer.expires_after_round,
        "parent_offer_id": offer.parent_offer_id,
        "proposed_by": offer.proposed_by,
        "simulation": True,
    }


def serialize_public_session(
    state: SessionState,
    *,
    messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Serialize SessionState for clients, stripping private fields unless in DEBRIEF."""
    is_debrief = state.phase == SessionPhase.DEBRIEF
    threshold = state.config.effective_offer_threshold(state.difficulty)

    investors_payload: list[dict[str, Any]] = []
    for inv in state.investors.values():
        entry: dict[str, Any] = {
            "id": inv.id,
            "name": inv.name,
            "role": inv.role,
            "public_persona": inv.public_persona,
            "status": str(inv.status),
            "posture": str(inv.posture(offer_threshold=threshold)),
            "risk_tolerance": inv.risk_tolerance,
        }
        if is_debrief:
            entry["private_objectives"] = dict(inv.private_objectives)
            entry["budget_total_inr"] = inv.budget_total_inr
            entry["budget_remaining_inr"] = inv.budget_remaining_inr
        investors_payload.append(entry)

    private_key_tokens = {
        str(k) for inv in state.investors.values() for k in inv.private_objectives
    }
    sanitized_messages: list[dict[str, Any]] = []
    for msg in messages or []:
        m = dict(msg)
        if not is_debrief:
            m.pop("tactical_bluff", None)
            m.pop("rationale", None)
            if isinstance(m.get("inferred_notes"), list) and private_key_tokens:
                m["inferred_notes"] = [
                    note
                    for note in m["inferred_notes"]
                    if not any(tok in str(note) for tok in private_key_tokens)
                ]
        sanitized_messages.append(m)

    return {
        "session_id": state.session_id,
        "simulation": True,
        "phase": str(state.phase),
        "round": state.round,
        "max_rounds": state.max_rounds,
        "status": str(state.status),
        "difficulty": str(state.difficulty),
        "founder": {
            "startup_name": state.founder.startup_name,
            "summary": state.founder.summary,
            "funding_ask_inr": state.founder.funding_ask_inr,
            "equity_offered_bps": state.founder.equity_offered_bps,
            "implied_post_money_valuation_inr": state.founder.implied_post_money_valuation_inr,
            "stage": state.founder.stage,
            "authorized_repo": state.founder.authorized_repo,
        },
        "investors": investors_payload,
        "claims": [c.model_dump() for c in state.claims.values()],
        "evidence": [e.model_dump() for e in state.evidence.values()],
        "objections": [o.model_dump() for o in state.objections.values()],
        "offers": [serialize_public_offer(o) for o in state.offers.values()],
        "total_equity_committed_bps": state.total_equity_committed_bps,
        "verdict_reason": state.verdict_reason,
        "manipulation_attempts_count": len(state.manipulation_attempts),
        "manipulation_attempts": list(state.manipulation_attempts) if is_debrief else [],
        "messages": sanitized_messages,
    }
