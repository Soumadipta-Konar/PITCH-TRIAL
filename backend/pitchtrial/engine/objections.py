"""Pure objection lifecycle handlers."""

from __future__ import annotations

from pitchtrial.engine.events import (
    EngineResult,
    OpenObjectionAction,
    RejectionCode,
    ResolveObjectionAction,
)
from pitchtrial.engine.models import InvestorStatus, ObjectionState, SessionState
from pitchtrial.engine.rules import accept, reject


def handle_open_objection(state: SessionState, action: OpenObjectionAction) -> EngineResult:
    obj = action.objection
    if obj.id in state.objections:
        return reject(
            state,
            RejectionCode.DUPLICATE_ENTITY,
            f"Objection {obj.id} already exists.",
        )
    investor = state.investors.get(obj.investor_id)
    if investor is None:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            f"Investor {obj.investor_id} not found.",
        )
    if investor.status != InvestorStatus.PARTICIPATING:
        return reject(
            state,
            RejectionCode.INVESTOR_NOT_PARTICIPATING,
            f"Investor {obj.investor_id} is not participating.",
        )
    if obj.target_claim_id is not None and obj.target_claim_id not in state.claims:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            f"Target claim {obj.target_claim_id} not found.",
        )

    new_objections = dict(state.objections)
    new_objections[obj.id] = obj.model_copy(update={"round_opened": state.round})
    return accept(
        state.model_copy(update={"objections": new_objections}),
        "objection_opened",
        action,
    )


def handle_resolve_objection(
    state: SessionState, action: ResolveObjectionAction
) -> EngineResult:
    existing = state.objections.get(action.objection_id)
    if existing is None:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            f"Objection {action.objection_id} not found.",
        )
    if existing.state in {ObjectionState.RESOLVED, ObjectionState.DISMISSED}:
        return reject(
            state,
            RejectionCode.INVALID_STATE,
            f"Objection {action.objection_id} is already closed ({existing.state}).",
        )
    for ev_id in action.evidence_refs:
        if ev_id not in state.evidence:
            return reject(
                state,
                RejectionCode.INVALID_ENTITY,
                f"Evidence {ev_id} not found.",
            )
    if action.new_state == ObjectionState.RESOLVED and not (
        action.evidence_refs or action.concession_note
    ):
        return reject(
            state,
            RejectionCode.EVIDENCE_REQUIRED,
            "Resolving an objection requires evidence references or an explicit concession note.",
        )

    merged_refs = tuple(dict.fromkeys((*existing.resolution_evidence_refs, *action.evidence_refs)))
    new_objections = dict(state.objections)
    new_objections[existing.id] = existing.model_copy(
        update={"state": action.new_state, "resolution_evidence_refs": merged_refs}
    )
    return accept(
        state.model_copy(update={"objections": new_objections}),
        "objection_resolved",
        action,
    )
