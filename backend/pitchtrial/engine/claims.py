"""Pure claim, evidence attachment, contradiction, and correction handlers."""

from __future__ import annotations

from pitchtrial.engine.events import (
    AttachEvidenceAction,
    CorrectClaimAction,
    EngineResult,
    MarkContradictionAction,
    RegisterClaimAction,
    RejectionCode,
)
from pitchtrial.engine.models import (
    ClaimStatus,
    InvestorStatus,
    Objection,
    ObjectionState,
    SessionState,
)
from pitchtrial.engine.rules import accept, reject


def handle_register_claim(state: SessionState, action: RegisterClaimAction) -> EngineResult:
    if action.claim.id in state.claims:
        return reject(
            state,
            RejectionCode.DUPLICATE_ENTITY,
            f"Claim {action.claim.id} already exists.",
            claim_id=action.claim.id,
        )
    claim = action.claim.model_copy(update={"round_made": state.round})
    new_claims = dict(state.claims)
    new_claims[claim.id] = claim
    return accept(
        state.model_copy(update={"claims": new_claims}),
        "claim_registered",
        action,
    )


def handle_attach_evidence(state: SessionState, action: AttachEvidenceAction) -> EngineResult:
    new_evidence = dict(state.evidence)
    new_evidence[action.evidence.id] = action.evidence

    new_claims = dict(state.claims)
    if action.target_claim_id is not None:
        target = new_claims.get(action.target_claim_id)
        if target is None:
            return reject(
                state,
                RejectionCode.INVALID_ENTITY,
                f"Target claim {action.target_claim_id} not found.",
                claim_id=action.target_claim_id,
            )
        refs = tuple(dict.fromkeys((*target.evidence_refs, action.evidence.id)))
        status_map = {
            "supports": ClaimStatus.SUPPORTED,
            "partially_supports": ClaimStatus.PARTIALLY_SUPPORTED,
            "contradicts": ClaimStatus.CONTRADICTED,
            # Absence of decisive evidence yields inconclusive, never contradicted.
            "inconclusive": ClaimStatus.INCONCLUSIVE,
        }
        new_status = status_map[action.support_kind]
        if target.status == ClaimStatus.CORRECTED_BY_FOUNDER and action.support_kind == "supports":
            new_status = ClaimStatus.SUPPORTED
        new_claims[target.id] = target.model_copy(
            update={"evidence_refs": refs, "status": new_status}
        )

    return accept(
        state.model_copy(update={"evidence": new_evidence, "claims": new_claims}),
        "evidence_attached",
        action,
    )


def handle_mark_contradiction(
    state: SessionState, action: MarkContradictionAction
) -> EngineResult:
    claim = state.claims.get(action.claim_id)
    other = state.claims.get(action.contradicting_claim_id)
    investor = state.investors.get(action.investor_id)
    if claim is None or other is None:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            "Both claim_id and contradicting_claim_id must exist.",
        )
    if claim.id == other.id:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            "A claim cannot contradict itself.",
        )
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
    if action.objection_id in state.objections:
        return reject(
            state,
            RejectionCode.DUPLICATE_ENTITY,
            f"Objection {action.objection_id} already exists.",
        )

    new_claims = dict(state.claims)
    new_claims[claim.id] = claim.model_copy(
        update={
            "status": ClaimStatus.CONTRADICTED,
            "contradicts_claim_ids": tuple(
                dict.fromkeys((*claim.contradicts_claim_ids, other.id))
            ),
        }
    )
    new_claims[other.id] = other.model_copy(
        update={
            "status": ClaimStatus.CONTRADICTED,
            "contradicts_claim_ids": tuple(
                dict.fromkeys((*other.contradicts_claim_ids, claim.id))
            ),
        }
    )

    new_objections = dict(state.objections)
    new_objections[action.objection_id] = Objection(
        id=action.objection_id,
        investor_id=action.investor_id,
        target_claim_id=claim.id,
        summary=action.summary,
        severity=action.severity,
        state=ObjectionState.OPEN,
        round_opened=state.round,
    )

    cred_cfg = state.config.credibility
    new_credibility = max(
        cred_cfg.min_value,
        state.founder_credibility - cred_cfg.penalty_unresolved_contradiction,
    )

    return accept(
        state.model_copy(
            update={
                "claims": new_claims,
                "objections": new_objections,
                "founder_credibility": new_credibility,
            }
        ),
        "contradiction_marked",
        action,
    )


def handle_correct_claim(state: SessionState, action: CorrectClaimAction) -> EngineResult:
    claim = state.claims.get(action.claim_id)
    if claim is None:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            f"Claim {action.claim_id} not found.",
        )
    if action.evidence_id is not None and action.evidence_id not in state.evidence:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            f"Evidence {action.evidence_id} not found.",
        )

    refs = claim.evidence_refs
    if action.evidence_id is not None:
        refs = tuple(dict.fromkeys((*refs, action.evidence_id)))

    new_claims = dict(state.claims)
    new_claims[claim.id] = claim.model_copy(
        update={
            "statement": action.corrected_statement,
            "metric": action.metric if action.metric is not None else claim.metric,
            "normalized_annual_inr": (
                action.normalized_annual_inr
                if action.normalized_annual_inr is not None
                else claim.normalized_annual_inr
            ),
            "status": ClaimStatus.CORRECTED_BY_FOUNDER,
            "evidence_refs": refs,
        }
    )

    cred_cfg = state.config.credibility
    if action.prompt_before_caught:
        new_credibility = min(
            cred_cfg.max_value, state.founder_credibility + cred_cfg.recovery_prompt_correction
        )
    else:
        # Late correction costs minor credibility penalty unless already backed by evidence.
        delta = (
            cred_cfg.recovery_prompt_correction
            if action.evidence_id is not None
            else -cred_cfg.penalty_first_overstatement
        )
        new_credibility = max(
            cred_cfg.min_value, min(cred_cfg.max_value, state.founder_credibility + delta)
        )

    return accept(
        state.model_copy(
            update={"claims": new_claims, "founder_credibility": new_credibility}
        ),
        "claim_corrected",
        action,
    )
