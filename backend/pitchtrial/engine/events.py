"""Typed engine actions, rejections, append-only events, and result envelopes."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pitchtrial.engine.models import (
    Claim,
    Evidence,
    Objection,
    ObjectionSeverity,
    ObjectionState,
    OfferContribution,
    SessionPhase,
    SessionState,
)


class RejectionCode(StrEnum):
    SESSION_TERMINATED = "session_terminated"
    INVALID_PHASE_TRANSITION = "invalid_phase_transition"
    INVALID_ENTITY = "invalid_entity"
    DUPLICATE_ENTITY = "duplicate_entity"
    INVALID_OFFER_TERMS = "invalid_offer_terms"
    EQUITY_CAP_EXCEEDED = "equity_cap_exceeded"
    BUDGET_EXCEEDED = "budget_exceeded"
    ROUND_COMMITMENT_LIMIT = "round_commitment_limit"
    INVESTOR_NOT_PARTICIPATING = "investor_not_participating"
    CRITICAL_OBJECTION_BLOCK = "critical_objection_block"
    LOW_CONFIDENCE = "low_confidence"
    OFFER_NOT_LIVE = "offer_not_live"
    OFFER_EXPIRED = "offer_expired"
    CONFLICTING_DEAL = "conflicting_deal"
    EVIDENCE_REQUIRED = "evidence_required"
    CONFIDENCE_BOUND_EXCEEDED = "confidence_bound_exceeded"
    INVALID_STATE = "invalid_state"


class Rejection(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: RejectionCode
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class AdvancePhaseAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["advance_phase"] = "advance_phase"
    target_phase: SessionPhase


class AdvanceRoundAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["advance_round"] = "advance_round"


class RegisterClaimAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["register_claim"] = "register_claim"
    claim: Claim


class AttachEvidenceAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["attach_evidence"] = "attach_evidence"
    evidence: Evidence
    target_claim_id: str | None = None
    support_kind: Literal["supports", "partially_supports", "contradicts", "inconclusive"] = (
        "supports"
    )


class MarkContradictionAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["mark_contradiction"] = "mark_contradiction"
    claim_id: str
    contradicting_claim_id: str
    investor_id: str
    objection_id: str
    summary: str = Field(min_length=1, max_length=500)
    severity: ObjectionSeverity = ObjectionSeverity.CRITICAL


class CorrectClaimAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["correct_claim"] = "correct_claim"
    claim_id: str
    corrected_statement: str = Field(min_length=1, max_length=1000)
    reason: str = Field(min_length=1, max_length=500)
    evidence_id: str | None = None
    metric: str | None = None
    normalized_annual_inr: int | None = Field(default=None, ge=0)
    prompt_before_caught: bool = False


class OpenObjectionAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["open_objection"] = "open_objection"
    objection: Objection


class ResolveObjectionAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["resolve_objection"] = "resolve_objection"
    objection_id: str
    evidence_refs: tuple[str, ...] = Field(default=())
    new_state: ObjectionState = ObjectionState.RESOLVED
    concession_note: str | None = Field(default=None, max_length=300)


class AdjustConfidenceAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["adjust_confidence"] = "adjust_confidence"
    investor_id: str
    delta: int
    reason_kind: Literal[
        "supported_evidence",
        "resolved_objection",
        "honest_correction",
        "contradiction",
        "evasion",
        "unsupported_claim",
    ]
    evidence_refs: tuple[str, ...] = Field(default=())
    resolved_objection_ids: tuple[str, ...] = Field(default=())
    contradiction_claim_ids: tuple[str, ...] = Field(default=())


class ProposeOfferAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["propose_offer"] = "propose_offer"
    offer_id: str = Field(min_length=1, max_length=64)
    contributions: tuple[OfferContribution, ...] = Field(min_length=1)
    conditions: tuple[str, ...] = Field(default=())
    expires_in_rounds: int | None = Field(default=None, ge=1, le=20)
    parent_offer_id: str | None = None


class CounterOfferAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["counter_offer"] = "counter_offer"
    offer_id: str = Field(min_length=1, max_length=64)
    parent_offer_id: str = Field(min_length=1, max_length=64)
    contributions: tuple[OfferContribution, ...] = Field(min_length=1)
    conditions: tuple[str, ...] = Field(default=())
    expires_in_rounds: int | None = Field(default=None, ge=1, le=20)
    actor_id: str = Field(default="founder", min_length=1, max_length=64)


class AcceptOfferAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["accept_offer"] = "accept_offer"
    offer_id: str = Field(min_length=1, max_length=64)
    actor_id: str = Field(default="founder", min_length=1, max_length=64)


class RejectOfferAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["reject_offer"] = "reject_offer"
    offer_id: str = Field(min_length=1, max_length=64)
    actor_id: str = Field(default="founder", min_length=1, max_length=64)


class WithdrawOfferAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["withdraw_offer"] = "withdraw_offer"
    offer_id: str = Field(min_length=1, max_length=64)
    investor_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(default="", max_length=300)


class EndInvestorParticipationAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["end_investor_participation"] = "end_investor_participation"
    investor_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(default="", max_length=300)


class AbandonSessionAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["abandon_session"] = "abandon_session"
    reason: str = Field(default="founder_walked_away", max_length=300)


class RecordManipulationAttemptAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["record_manipulation_attempt"] = "record_manipulation_attempt"
    message_excerpt: str = Field(min_length=1, max_length=500)


class DrawRandomAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: Literal["draw_random"] = "draw_random"
    purpose: str = Field(min_length=1, max_length=100)
    upper_bound: int = Field(ge=1, le=1_000_000)


EngineAction = Annotated[
    AdvancePhaseAction
    | AdvanceRoundAction
    | RegisterClaimAction
    | AttachEvidenceAction
    | MarkContradictionAction
    | CorrectClaimAction
    | OpenObjectionAction
    | ResolveObjectionAction
    | AdjustConfidenceAction
    | ProposeOfferAction
    | CounterOfferAction
    | AcceptOfferAction
    | RejectOfferAction
    | WithdrawOfferAction
    | EndInvestorParticipationAction
    | AbandonSessionAction
    | RecordManipulationAttemptAction
    | DrawRandomAction,
    Field(discriminator="action_type"),
]


class EngineEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    seq: int = Field(ge=1)
    event_type: str
    round: int = Field(ge=1)
    phase: SessionPhase
    action: EngineAction
    metadata: dict[str, Any] = Field(default_factory=dict)


class EngineResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    accepted: bool
    state: SessionState
    events: tuple[EngineEvent, ...] = Field(default=())
    rejection: Rejection | None = None
