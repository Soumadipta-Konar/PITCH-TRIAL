"""Pure evidence-gated and round-bounded investor confidence updates."""

from __future__ import annotations

from pitchtrial.engine.events import (
    AdjustConfidenceAction,
    EngineResult,
    RejectionCode,
)
from pitchtrial.engine.models import InvestorStatus, ObjectionState, SessionState
from pitchtrial.engine.rules import accept, reject


def handle_adjust_confidence(
    state: SessionState, action: AdjustConfidenceAction
) -> EngineResult:
    investor = state.investors.get(action.investor_id)
    if investor is None:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            f"Investor {action.investor_id} not found.",
        )
    if investor.status != InvestorStatus.PARTICIPATING:
        return reject(
            state,
            RejectionCode.INVESTOR_NOT_PARTICIPATING,
            f"Investor {action.investor_id} is not participating.",
        )

    conf_cfg = state.config.confidence
    if action.delta == 0:
        return reject(
            state,
            RejectionCode.CONFIDENCE_BOUND_EXCEEDED,
            "Confidence delta cannot be zero.",
        )

    # Validate referenced entities first.
    for ev_id in action.evidence_refs:
        if ev_id not in state.evidence:
            return reject(
                state,
                RejectionCode.INVALID_ENTITY,
                f"Evidence {ev_id} not found.",
            )
    for obj_id in action.resolved_objection_ids:
        obj = state.objections.get(obj_id)
        if obj is None:
            return reject(
                state,
                RejectionCode.INVALID_ENTITY,
                f"Objection {obj_id} not found.",
            )
        if obj.state != ObjectionState.RESOLVED:
            return reject(
                state,
                RejectionCode.INVALID_STATE,
                f"Objection {obj_id} is not resolved.",
            )
    for claim_id in action.contradiction_claim_ids:
        if claim_id not in state.claims:
            return reject(
                state,
                RejectionCode.INVALID_ENTITY,
                f"Claim {claim_id} not found.",
            )

    if action.delta > 0:
        if action.reason_kind not in {
            "supported_evidence",
            "resolved_objection",
            "honest_correction",
        }:
            return reject(
                state,
                RejectionCode.EVIDENCE_REQUIRED,
                "Positive confidence change requires an evidence/objection-based reason_kind.",
            )
        if not action.evidence_refs and not action.resolved_objection_ids:
            return reject(
                state,
                RejectionCode.EVIDENCE_REQUIRED,
                "Confidence cannot increase without validated evidence or resolved objections.",
            )
        remaining_up = conf_cfg.max_delta_up_per_round - investor.confidence_gain_this_round
        if remaining_up <= 0:
            return reject(
                state,
                RejectionCode.CONFIDENCE_BOUND_EXCEEDED,
                "Per-round positive confidence bound already reached.",
            )
        applied_delta = min(action.delta, remaining_up)
        new_conf = min(conf_cfg.max_value, investor.confidence + applied_delta)
        actual_gain = new_conf - investor.confidence
        new_investor = investor.model_copy(
            update={
                "confidence": new_conf,
                "confidence_gain_this_round": investor.confidence_gain_this_round + actual_gain,
            }
        )
    else:
        if action.reason_kind not in {"contradiction", "evasion", "unsupported_claim"}:
            return reject(
                state,
                RejectionCode.INVALID_STATE,
                "Negative confidence change requires contradiction/evasion/unsupported_claim.",
            )
        diff_params = state.config.difficulty.levels.get(state.difficulty)
        mult_pct = diff_params.contradiction_penalty_multiplier_pct if diff_params else 100
        scaled_abs = (abs(action.delta) * mult_pct) // 100
        remaining_down = (
            conf_cfg.max_delta_down_per_round - investor.confidence_loss_this_round
        )
        if remaining_down <= 0:
            return reject(
                state,
                RejectionCode.CONFIDENCE_BOUND_EXCEEDED,
                "Per-round negative confidence bound already reached.",
            )
        applied_loss = min(scaled_abs, remaining_down)
        new_conf = max(conf_cfg.min_value, investor.confidence - applied_loss)
        actual_loss = investor.confidence - new_conf
        new_investor = investor.model_copy(
            update={
                "confidence": new_conf,
                "confidence_loss_this_round": investor.confidence_loss_this_round + actual_loss,
            }
        )

    new_investors = dict(state.investors)
    new_investors[investor.id] = new_investor
    return accept(
        state.model_copy(update={"investors": new_investors}),
        "confidence_adjusted",
        action,
        metadata={"new_confidence": new_investor.confidence},
    )
