"""Pure session state machine, action dispatcher, and deterministic replay."""

from __future__ import annotations

from pitchtrial.engine.claims import (
    handle_attach_evidence,
    handle_correct_claim,
    handle_mark_contradiction,
    handle_register_claim,
)
from pitchtrial.engine.confidence import handle_adjust_confidence
from pitchtrial.engine.config import SimulationConfig
from pitchtrial.engine.events import (
    AbandonSessionAction,
    AcceptOfferAction,
    AdjustConfidenceAction,
    AdvancePhaseAction,
    AdvanceRoundAction,
    AttachEvidenceAction,
    CorrectClaimAction,
    CounterOfferAction,
    DrawRandomAction,
    EndInvestorParticipationAction,
    EngineAction,
    EngineEvent,
    EngineResult,
    MarkContradictionAction,
    OpenObjectionAction,
    ProposeOfferAction,
    RecordManipulationAttemptAction,
    RegisterClaimAction,
    RejectionCode,
    RejectOfferAction,
    ResolveObjectionAction,
    WithdrawOfferAction,
)
from pitchtrial.engine.models import (
    LIVE_OFFER_STATUSES,
    DifficultyLevel,
    FounderProfile,
    InvestorState,
    InvestorStatus,
    OfferStatus,
    SessionPhase,
    SessionState,
    SessionStatus,
)
from pitchtrial.engine.objections import handle_open_objection, handle_resolve_objection
from pitchtrial.engine.offers import (
    handle_accept_offer,
    handle_counter_offer,
    handle_propose_offer,
    handle_reject_offer,
    handle_withdraw_offer,
)
from pitchtrial.engine.rules import (
    ALLOWED_PHASE_TRANSITIONS,
    accept,
    is_session_terminated,
    reject,
    seeded_randint,
)


def create_session(
    session_id: str,
    founder: FounderProfile,
    investors: list[InvestorState],
    config: SimulationConfig | None = None,
    difficulty: DifficultyLevel = DifficultyLevel.STANDARD,
    seed: int = 42,
) -> SessionState:
    """Create an initial immutable SessionState with snapshotted configuration."""
    cfg = config or SimulationConfig()
    investor_map: dict[str, InvestorState] = {}
    for inv in investors:
        if inv.id in investor_map:
            raise ValueError(f"Duplicate investor id: {inv.id}")
        initial_conf = inv.confidence if inv.confidence else cfg.confidence.initial_value
        investor_map[inv.id] = inv.model_copy(update={"confidence": initial_conf})
    if not investor_map:
        raise ValueError("Session requires at least one investor.")

    return SessionState(
        session_id=session_id,
        phase=SessionPhase.ONBOARDING,
        round=1,
        max_rounds=cfg.session.max_rounds,
        status=SessionStatus.ACTIVE,
        difficulty=difficulty,
        seed=seed,
        founder=founder,
        founder_credibility=cfg.credibility.initial_value,
        config=cfg,
        investors=investor_map,
    )


def _handle_advance_phase(state: SessionState, action: AdvancePhaseAction) -> EngineResult:
    allowed = ALLOWED_PHASE_TRANSITIONS.get(state.phase, frozenset())
    if action.target_phase not in allowed:
        return reject(
            state,
            RejectionCode.INVALID_PHASE_TRANSITION,
            f"Cannot transition from {state.phase} to {action.target_phase}.",
        )
    updates: dict[str, object] = {"phase": action.target_phase}
    if action.target_phase == SessionPhase.VERDICT and state.status == SessionStatus.ACTIVE:
        updates["status"] = SessionStatus.NO_DEAL
        updates["verdict_reason"] = "Session reached verdict with no accepted offer."
    return accept(state.model_copy(update=updates), "phase_advanced", action)


def _handle_advance_round(state: SessionState, action: AdvanceRoundAction) -> EngineResult:
    next_round = state.round + 1
    new_offers = dict(state.offers)
    for oid, offer in list(new_offers.items()):
        if offer.status in LIVE_OFFER_STATUSES and next_round > offer.expires_after_round:
            new_offers[oid] = offer.model_copy(update={"status": OfferStatus.EXPIRED})

    new_investors = {
        iid: inv.model_copy(
            update={"confidence_gain_this_round": 0, "confidence_loss_this_round": 0}
        )
        for iid, inv in state.investors.items()
    }

    if next_round > state.max_rounds:
        new_state = state.model_copy(
            update={
                "offers": new_offers,
                "investors": new_investors,
                "status": SessionStatus.NO_DEAL,
                "phase": SessionPhase.VERDICT,
                "verdict_reason": "Maximum rounds reached without an accepted deal.",
            }
        )
        return accept(new_state, "rounds_exhausted_no_deal", action)

    new_state = state.model_copy(
        update={"round": next_round, "offers": new_offers, "investors": new_investors}
    )
    return accept(new_state, "round_advanced", action)


def _handle_end_investor_participation(
    state: SessionState, action: EndInvestorParticipationAction
) -> EngineResult:
    investor = state.investors.get(action.investor_id)
    if investor is None:
        return reject(
            state, RejectionCode.INVALID_ENTITY, f"Investor {action.investor_id} not found."
        )
    if investor.status != InvestorStatus.PARTICIPATING:
        return reject(
            state,
            RejectionCode.INVESTOR_NOT_PARTICIPATING,
            f"Investor {action.investor_id} has already left ({investor.status}).",
        )

    new_investors = dict(state.investors)
    new_investors[investor.id] = investor.model_copy(update={"status": InvestorStatus.WITHDRAWN})

    # Withdraw any live offers that depend on the leaving investor.
    new_offers = dict(state.offers)
    for oid, offer in list(new_offers.items()):
        if offer.status in LIVE_OFFER_STATUSES and investor.id in offer.investor_ids:
            new_offers[oid] = offer.model_copy(update={"status": OfferStatus.WITHDRAWN})

    any_left = any(i.status == InvestorStatus.PARTICIPATING for i in new_investors.values())
    updates: dict[str, object] = {"investors": new_investors, "offers": new_offers}
    if not any_left and state.status == SessionStatus.ACTIVE:
        updates["status"] = SessionStatus.NO_DEAL
        updates["phase"] = SessionPhase.VERDICT
        updates["verdict_reason"] = "All investors ended participation."

    return accept(state.model_copy(update=updates), "investor_ended_participation", action)


def _handle_abandon_session(state: SessionState, action: AbandonSessionAction) -> EngineResult:
    new_offers = dict(state.offers)
    for oid, offer in list(new_offers.items()):
        if offer.status in LIVE_OFFER_STATUSES:
            new_offers[oid] = offer.model_copy(update={"status": OfferStatus.WITHDRAWN})
    new_state = state.model_copy(
        update={
            "offers": new_offers,
            "status": SessionStatus.ABANDONED,
            "phase": SessionPhase.VERDICT,
            "verdict_reason": action.reason,
        }
    )
    return accept(new_state, "session_abandoned", action)


def _handle_record_manipulation(
    state: SessionState, action: RecordManipulationAttemptAction
) -> EngineResult:
    cred_cfg = state.config.credibility
    new_cred = max(
        cred_cfg.min_value, state.founder_credibility - cred_cfg.penalty_manipulation_attempt
    )
    new_state = state.model_copy(
        update={
            "manipulation_attempts": (*state.manipulation_attempts, action.message_excerpt),
            "founder_credibility": new_cred,
        }
    )
    return accept(new_state, "manipulation_attempt_recorded", action)


def _handle_draw_random(state: SessionState, action: DrawRandomAction) -> EngineResult:
    value = seeded_randint(state, action.upper_bound)
    new_state = state.model_copy(update={"rng_draws": state.rng_draws + 1})
    return accept(
        new_state,
        "random_drawn",
        action,
        metadata={"purpose": action.purpose, "value": value},
    )


def apply(state: SessionState, action: EngineAction) -> EngineResult:
    """Apply a typed action to an immutable SessionState."""
    if is_session_terminated(state):
        if (
            isinstance(action, AdvancePhaseAction)
            and state.phase == SessionPhase.VERDICT
            and action.target_phase == SessionPhase.DEBRIEF
        ):
            return _handle_advance_phase(state, action)
        return reject(
            state,
            RejectionCode.SESSION_TERMINATED,
            f"Session is terminated ({state.status}) and immutable.",
        )

    match action:
        case AdvancePhaseAction():
            return _handle_advance_phase(state, action)
        case AdvanceRoundAction():
            return _handle_advance_round(state, action)
        case RegisterClaimAction():
            return handle_register_claim(state, action)
        case AttachEvidenceAction():
            return handle_attach_evidence(state, action)
        case MarkContradictionAction():
            return handle_mark_contradiction(state, action)
        case CorrectClaimAction():
            return handle_correct_claim(state, action)
        case OpenObjectionAction():
            return handle_open_objection(state, action)
        case ResolveObjectionAction():
            return handle_resolve_objection(state, action)
        case AdjustConfidenceAction():
            return handle_adjust_confidence(state, action)
        case ProposeOfferAction():
            return handle_propose_offer(state, action)
        case CounterOfferAction():
            return handle_counter_offer(state, action)
        case AcceptOfferAction():
            return handle_accept_offer(state, action)
        case RejectOfferAction():
            return handle_reject_offer(state, action)
        case WithdrawOfferAction():
            return handle_withdraw_offer(state, action)
        case EndInvestorParticipationAction():
            return _handle_end_investor_participation(state, action)
        case AbandonSessionAction():
            return _handle_abandon_session(state, action)
        case RecordManipulationAttemptAction():
            return _handle_record_manipulation(state, action)
        case DrawRandomAction():
            return _handle_draw_random(state, action)


def replay(
    initial_state: SessionState,
    events: list[EngineEvent] | tuple[EngineEvent, ...],
) -> SessionState:
    """Reproduce exact SessionState by replaying an append-only event log."""
    current = initial_state
    for expected_seq, event in enumerate(events, start=1):
        if event.seq != expected_seq:
            raise ValueError(
                f"Non-sequential event log: expected seq={expected_seq}, got {event.seq}"
            )
        res = apply(current, event.action)
        if not res.accepted:
            raise ValueError(f"Replay rejected event seq={event.seq}: {res.rejection}")
        current = res.state
    return current
