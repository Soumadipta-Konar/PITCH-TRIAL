"""Pydantic v2 discriminated-union schemas for LLM-proposed investor turn actions."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pitchtrial.engine.models import ObjectionSeverity


class BaseInvestorAction(BaseModel):
    """Common fields required on every investor action proposal."""

    model_config = ConfigDict(frozen=True)

    investor_id: str = Field(min_length=1, max_length=64)
    target_ids: tuple[str, ...] = Field(default=())
    message: str = Field(min_length=1, max_length=1500)
    rationale: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Observable factors only; must cite claim/evidence/objection IDs when relevant."
        ),
    )
    tactical_bluff: bool = Field(
        default=False,
        description="True only for in-simulation bluffs about preferences/willingness/deadlines.",
    )
    cited_evidence_ids: tuple[str, ...] = Field(default=())
    presents_factual_evidence: bool = Field(
        default=False,
        description="If true, cited_evidence_ids must be non-empty.",
    )

    @model_validator(mode="after")
    def _enforce_evidence_citation_rule(self) -> BaseInvestorAction:
        if self.presents_factual_evidence and not self.cited_evidence_ids:
            raise ValueError(
                "Unsourced factual assertion rejected: presents_factual_evidence=True "
                "requires at least one valid cited_evidence_ids entry."
            )
        return self


class AskQuestionAction(BaseInvestorAction):
    action_type: Literal["ask_question"] = "ask_question"


class ChallengeClaimAction(BaseInvestorAction):
    action_type: Literal["challenge_claim"] = "challenge_claim"
    claim_id: str = Field(min_length=1, max_length=64)
    severity: ObjectionSeverity = ObjectionSeverity.MAJOR


class RequestEvidenceAction(BaseInvestorAction):
    action_type: Literal["request_evidence"] = "request_evidence"
    requested_artifact: str = Field(min_length=1, max_length=300)


class RetrieveEvidenceToolAction(BaseInvestorAction):
    """Tool request to search session/curated evidence; does not mutate deal state."""

    action_type: Literal["retrieve_evidence"] = "retrieve_evidence"
    query: str = Field(min_length=2, max_length=300)


class RespondToInvestorAction(BaseInvestorAction):
    action_type: Literal["respond_to_investor"] = "respond_to_investor"
    recipient_investor_id: str = Field(min_length=1, max_length=64)


class ProposeOfferProposalAction(BaseInvestorAction):
    action_type: Literal["propose_offer"] = "propose_offer"
    amount_inr: int = Field(gt=0)
    equity_bps: int = Field(ge=1, le=9999)
    conditions: tuple[str, ...] = Field(default=())


class ReviseOfferProposalAction(BaseInvestorAction):
    action_type: Literal["revise_offer"] = "revise_offer"
    parent_offer_id: str = Field(min_length=1, max_length=64)
    amount_inr: int = Field(gt=0)
    equity_bps: int = Field(ge=1, le=9999)
    conditions: tuple[str, ...] = Field(default=())


class WithdrawOfferProposalAction(BaseInvestorAction):
    action_type: Literal["withdraw_offer"] = "withdraw_offer"
    offer_id: str = Field(min_length=1, max_length=64)


class RejectInvestmentAction(BaseInvestorAction):
    action_type: Literal["reject_investment"] = "reject_investment"


class RequestClarificationAction(BaseInvestorAction):
    action_type: Literal["request_clarification"] = "request_clarification"


class EndParticipationProposalAction(BaseInvestorAction):
    action_type: Literal["end_participation"] = "end_participation"


InvestorTurnAction = Annotated[
    AskQuestionAction
    | ChallengeClaimAction
    | RequestEvidenceAction
    | RetrieveEvidenceToolAction
    | RespondToInvestorAction
    | ProposeOfferProposalAction
    | ReviseOfferProposalAction
    | WithdrawOfferProposalAction
    | RejectInvestmentAction
    | RequestClarificationAction
    | EndParticipationProposalAction,
    Field(discriminator="action_type"),
]


class InvestorTurnEnvelope(BaseModel):
    """Wrapper schema for structured JSON responses from any LLM provider."""

    model_config = ConfigDict(frozen=True)

    action: InvestorTurnAction
    inferred_notes: tuple[str, ...] = Field(
        default=(),
        description="Explicitly labeled uncertain inferences (never stated as verified facts).",
    )
