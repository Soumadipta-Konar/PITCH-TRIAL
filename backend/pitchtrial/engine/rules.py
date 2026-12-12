"""Shared pure deterministic rule helpers for PitchTrial engine."""

from __future__ import annotations

import random

from pitchtrial.engine.events import (
    EngineAction,
    EngineEvent,
    EngineResult,
    Rejection,
    RejectionCode,
)
from pitchtrial.engine.models import (
    LIVE_OFFER_STATUSES,
    TERMINAL_SESSION_STATUSES,
    InvestorState,
    ObjectionSeverity,
    ObjectionState,
    SessionPhase,
    SessionState,
)

ALLOWED_PHASE_TRANSITIONS: dict[SessionPhase, frozenset[SessionPhase]] = {
    SessionPhase.ONBOARDING: frozenset({SessionPhase.OPENING_PITCH}),
    SessionPhase.OPENING_PITCH: frozenset({SessionPhase.INVESTOR_ASSESSMENT}),
    SessionPhase.INVESTOR_ASSESSMENT: frozenset(
        {SessionPhase.CROSS_EXAMINATION, SessionPhase.INVESTOR_DELIBERATION}
    ),
    SessionPhase.CROSS_EXAMINATION: frozenset(
        {
            SessionPhase.FOUNDER_DEFENSE,
            SessionPhase.INVESTOR_DELIBERATION,
            SessionPhase.NEGOTIATION,
        }
    ),
    SessionPhase.FOUNDER_DEFENSE: frozenset(
        {
            SessionPhase.CROSS_EXAMINATION,
            SessionPhase.INVESTOR_DELIBERATION,
            SessionPhase.NEGOTIATION,
        }
    ),
    SessionPhase.INVESTOR_DELIBERATION: frozenset(
        {
            SessionPhase.CROSS_EXAMINATION,
            SessionPhase.NEGOTIATION,
            SessionPhase.VERDICT,
        }
    ),
    SessionPhase.NEGOTIATION: frozenset(
        {
            SessionPhase.CROSS_EXAMINATION,
            SessionPhase.INVESTOR_DELIBERATION,
            SessionPhase.VERDICT,
        }
    ),
    SessionPhase.VERDICT: frozenset({SessionPhase.DEBRIEF}),
    SessionPhase.DEBRIEF: frozenset(),
}


def reject(
    state: SessionState,
    code: RejectionCode,
    message: str,
    **details: object,
) -> EngineResult:
    """Return an unchanged state with a typed Rejection."""
    return EngineResult(
        accepted=False,
        state=state,
        events=(),
        rejection=Rejection(code=code, message=message, details=dict(details)),
    )


def accept(
    new_state: SessionState,
    event_type: str,
    action: EngineAction,
    metadata: dict[str, object] | None = None,
) -> EngineResult:
    """Increment event_count, append an EngineEvent, and return accepted EngineResult."""
    seq = new_state.event_count + 1
    final_state = new_state.model_copy(update={"event_count": seq})
    event = EngineEvent(
        seq=seq,
        event_type=event_type,
        round=final_state.round,
        phase=final_state.phase,
        action=action,
        metadata=metadata or {},
    )
    return EngineResult(accepted=True, state=final_state, events=(event,), rejection=None)


def is_session_terminated(state: SessionState) -> bool:
    return state.status in TERMINAL_SESSION_STATUSES


def pending_offer_exposure(
    state: SessionState,
    investor_id: str,
    exclude_offer_id: str | None = None,
) -> int:
    """Compute total INR currently tied up in live offers for an investor."""
    total = 0
    for offer in state.offers.values():
        if offer.id == exclude_offer_id:
            continue
        if offer.status not in LIVE_OFFER_STATUSES:
            continue
        for contrib in offer.contributions:
            if contrib.investor_id == investor_id:
                total += contrib.amount_inr
    return total


def has_critical_open_objection(state: SessionState, investor_id: str) -> bool:
    """Return True if investor has an open critical objection."""
    return any(
        obj.investor_id == investor_id
        and obj.severity == ObjectionSeverity.CRITICAL
        and obj.state == ObjectionState.OPEN
        for obj in state.objections.values()
    )


def get_investor(state: SessionState, investor_id: str) -> InvestorState | None:
    return state.investors.get(investor_id)


def seeded_randint(state: SessionState, upper_bound: int) -> int:
    """Deterministic integer in [0, upper_bound - 1] seeded by session seed + rng_draws."""
    rng = random.Random(f"{state.seed}:{state.rng_draws}")
    return rng.randrange(0, upper_bound)
