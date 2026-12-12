"""Per-investor tool allow-lists and action/reference validation."""

from __future__ import annotations

from pitchtrial.agents.personas import InvestorPersonaConfig
from pitchtrial.engine.models import SessionPhase, SessionState
from pitchtrial.llm.schemas import (
    ChallengeClaimAction,
    InvestorTurnAction,
    InvestorTurnEnvelope,
    ProposeOfferProposalAction,
    RespondToInvestorAction,
    ReviseOfferProposalAction,
    WithdrawOfferProposalAction,
)

PHASE_PERMITTED_ACTIONS: dict[SessionPhase, frozenset[str]] = {
    SessionPhase.ONBOARDING: frozenset({"request_clarification"}),
    SessionPhase.OPENING_PITCH: frozenset(
        {"ask_question", "challenge_claim", "request_evidence", "request_clarification"}
    ),
    SessionPhase.INVESTOR_ASSESSMENT: frozenset(
        {"ask_question", "challenge_claim", "request_evidence", "retrieve_evidence"}
    ),
    SessionPhase.CROSS_EXAMINATION: frozenset(
        {
            "ask_question",
            "challenge_claim",
            "request_evidence",
            "retrieve_evidence",
            "request_clarification",
            "reject_investment",
            "end_participation",
        }
    ),
    SessionPhase.FOUNDER_DEFENSE: frozenset(
        {
            "ask_question",
            "challenge_claim",
            "request_evidence",
            "retrieve_evidence",
            "request_clarification",
            "propose_offer",
            "reject_investment",
            "end_participation",
        }
    ),
    SessionPhase.INVESTOR_DELIBERATION: frozenset(
        {
            "respond_to_investor",
            "ask_question",
            "challenge_claim",
            "propose_offer",
            "reject_investment",
            "end_participation",
        }
    ),
    SessionPhase.NEGOTIATION: frozenset(
        {
            "propose_offer",
            "revise_offer",
            "withdraw_offer",
            "respond_to_investor",
            "reject_investment",
            "end_participation",
            "request_clarification",
        }
    ),
    SessionPhase.VERDICT: frozenset({"request_clarification"}),
    SessionPhase.DEBRIEF: frozenset({"request_clarification"}),
}


def validate_proposed_action(
    envelope: InvestorTurnEnvelope,
    *,
    state: SessionState,
    persona: InvestorPersonaConfig,
    available_evidence_ids: set[str] | None = None,
) -> list[str]:
    """Verify action identity, allow-lists, and referenced IDs exist in state."""
    action: InvestorTurnAction = envelope.action
    errors: list[str] = []

    if action.investor_id != persona.id:
        errors.append(
            f"investor_id mismatch: expected '{persona.id}', got '{action.investor_id}'."
        )

    if action.action_type not in persona.permitted_actions:
        errors.append(f"Action '{action.action_type}' not in persona permitted_actions.")

    phase_allowed = PHASE_PERMITTED_ACTIONS.get(state.phase, frozenset())
    if action.action_type not in phase_allowed and action.action_type not in {
        "request_clarification",
        "ask_question",
    }:
        errors.append(
            f"Action '{action.action_type}' not allowed during phase '{state.phase}'."
        )

    valid_ids = (
        set(state.claims.keys())
        | set(state.evidence.keys())
        | set(state.objections.keys())
        | set(state.offers.keys())
        | (available_evidence_ids or set())
    )
    for tid in action.target_ids:
        if tid not in valid_ids:
            errors.append(f"Referenced target_id '{tid}' does not exist in session state.")

    known_ev = set(state.evidence.keys()) | (available_evidence_ids or set())
    for ev_id in action.cited_evidence_ids:
        if ev_id not in known_ev:
            errors.append(f"Cited evidence_id '{ev_id}' does not exist.")

    if isinstance(action, ChallengeClaimAction) and action.claim_id not in state.claims:
        errors.append(f"Challenged claim_id '{action.claim_id}' does not exist.")

    if isinstance(action, RespondToInvestorAction):
        if action.recipient_investor_id not in state.investors:
            errors.append(
                f"recipient_investor_id '{action.recipient_investor_id}' does not exist."
            )
        if action.recipient_investor_id == persona.id:
            errors.append("Investor cannot respond_to_investor to itself.")

    if (
        isinstance(action, ReviseOfferProposalAction)
        and action.parent_offer_id not in state.offers
    ):
        errors.append(f"parent_offer_id '{action.parent_offer_id}' does not exist.")

    if isinstance(action, WithdrawOfferProposalAction) and action.offer_id not in state.offers:
        errors.append(f"offer_id '{action.offer_id}' does not exist.")

    if isinstance(action, ProposeOfferProposalAction):
        inv = state.investors[persona.id]
        if action.amount_inr > inv.budget_remaining_inr:
            errors.append(
                f"Proposed amount {action.amount_inr} exceeds budget {inv.budget_remaining_inr}."
            )

    return errors
