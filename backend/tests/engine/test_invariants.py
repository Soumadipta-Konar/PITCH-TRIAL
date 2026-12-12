"""Unit tests covering deterministic deal, budget, equity, and confidence invariants."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from pitchtrial.engine import (
    Claim,
    ClaimStatus,
    Evidence,
    FounderProfile,
    InvestorPosture,
    InvestorState,
    Objection,
    ObjectionSeverity,
    ObjectionState,
    OfferContribution,
    OfferStatus,
    RejectionCode,
    ReliabilityClass,
    SessionPhase,
    SessionState,
    SessionStatus,
    SimulationConfig,
    apply,
    create_session,
)
from pitchtrial.engine.events import (
    AbandonSessionAction,
    AcceptOfferAction,
    AdjustConfidenceAction,
    AdvancePhaseAction,
    AdvanceRoundAction,
    AttachEvidenceAction,
    CounterOfferAction,
    DrawRandomAction,
    EndInvestorParticipationAction,
    OpenObjectionAction,
    ProposeOfferAction,
    RegisterClaimAction,
    RejectOfferAction,
    ResolveObjectionAction,
    WithdrawOfferAction,
)


def make_session(
    *,
    conf_a: int = 70,
    conf_b: int = 70,
    budget_a: int = 10_000_000,
    budget_b: int = 10_000_000,
    seed: int = 42,
) -> SessionState:
    founder = FounderProfile(
        startup_name="TestCo",
        summary="B2B logistics telemetry",
        funding_ask_inr=10_000_000,
        equity_offered_bps=1000,
    )
    investors = [
        InvestorState(
            id="inv_a",
            name="Investor A",
            role="Financial Skeptic",
            public_persona="Numbers focused",
            budget_total_inr=budget_a,
            budget_remaining_inr=budget_a,
            confidence=conf_a,
        ),
        InvestorState(
            id="inv_b",
            name="Investor B",
            role="Technical Skeptic",
            public_persona="Architecture focused",
            budget_total_inr=budget_b,
            budget_remaining_inr=budget_b,
            confidence=conf_b,
        ),
    ]
    return create_session("sess-1", founder, investors, config=SimulationConfig(), seed=seed)


def test_offer_amounts_and_equity_bounds() -> None:
    with pytest.raises(ValidationError):
        OfferContribution(investor_id="inv_a", amount_inr=0, equity_bps=500)
    with pytest.raises(ValidationError):
        OfferContribution(investor_id="inv_a", amount_inr=-100, equity_bps=500)
    with pytest.raises(ValidationError):
        OfferContribution(investor_id="inv_a", amount_inr=1_000_000, equity_bps=0)
    with pytest.raises(ValidationError):
        OfferContribution(investor_id="inv_a", amount_inr=1_000_000, equity_bps=10_000)


def test_equity_cap_enforced_at_49_percent() -> None:
    s = make_session()
    res = apply(
        s,
        ProposeOfferAction(
            offer_id="off_too_big",
            contributions=(
                OfferContribution(investor_id="inv_a", amount_inr=5_000_000, equity_bps=5000),
            ),
        ),
    )
    assert not res.accepted
    assert res.rejection is not None
    assert res.rejection.code == RejectionCode.EQUITY_CAP_EXCEEDED


def test_budget_pending_exposure_cannot_exceed_remaining() -> None:
    s = make_session(budget_a=5_000_000)
    r1 = apply(
        s,
        ProposeOfferAction(
            offer_id="off_1",
            contributions=(
                OfferContribution(investor_id="inv_a", amount_inr=4_000_000, equity_bps=500),
            ),
        ),
    )
    assert r1.accepted
    # Advance round so round-slot limit resets, then try another 2M (4M + 2M > 5M budget).
    r2 = apply(r1.state, AdvanceRoundAction())
    assert r2.accepted
    r3 = apply(
        r2.state,
        ProposeOfferAction(
            offer_id="off_2",
            contributions=(
                OfferContribution(investor_id="inv_a", amount_inr=2_000_000, equity_bps=400),
            ),
        ),
    )
    assert not r3.accepted
    assert r3.rejection is not None
    assert r3.rejection.code == RejectionCode.BUDGET_EXCEEDED


def test_duplicate_round_commitment_blocked() -> None:
    s = make_session()
    r1 = apply(
        s,
        ProposeOfferAction(
            offer_id="off_1",
            contributions=(
                OfferContribution(investor_id="inv_a", amount_inr=2_000_000, equity_bps=500),
            ),
        ),
    )
    assert r1.accepted
    r2 = apply(
        r1.state,
        ProposeOfferAction(
            offer_id="off_2",
            contributions=(
                OfferContribution(investor_id="inv_a", amount_inr=2_000_000, equity_bps=500),
            ),
        ),
    )
    assert not r2.accepted
    assert r2.rejection is not None
    assert r2.rejection.code == RejectionCode.ROUND_COMMITMENT_LIMIT


def test_joint_offer_is_all_or_nothing() -> None:
    # inv_b has low confidence (40 < 60), so joint offer with inv_a + inv_b must fail atomically.
    s = make_session(conf_a=75, conf_b=40)
    res = apply(
        s,
        ProposeOfferAction(
            offer_id="off_joint",
            contributions=(
                OfferContribution(investor_id="inv_a", amount_inr=3_000_000, equity_bps=500),
                OfferContribution(investor_id="inv_b", amount_inr=3_000_000, equity_bps=500),
            ),
        ),
    )
    assert not res.accepted
    assert res.rejection is not None
    assert res.rejection.code == RejectionCode.LOW_CONFIDENCE
    assert "off_joint" not in res.state.offers
    assert res.state.investors["inv_a"].offers_created_by_round == {}


def test_critical_objection_blocks_only_owner() -> None:
    s = make_session(conf_a=80, conf_b=80)
    r1 = apply(
        s,
        OpenObjectionAction(
            objection=Objection(
                id="obj_crit",
                investor_id="inv_a",
                summary="Unreconciled revenue",
                severity=ObjectionSeverity.CRITICAL,
            )
        ),
    )
    assert r1.accepted

    # inv_a is blocked
    r_a = apply(
        r1.state,
        ProposeOfferAction(
            offer_id="off_a",
            contributions=(
                OfferContribution(investor_id="inv_a", amount_inr=3_000_000, equity_bps=500),
            ),
        ),
    )
    assert not r_a.accepted
    assert r_a.rejection is not None
    assert r_a.rejection.code == RejectionCode.CRITICAL_OBJECTION_BLOCK

    # inv_b is NOT blocked
    r_b = apply(
        r1.state,
        ProposeOfferAction(
            offer_id="off_b",
            contributions=(
                OfferContribution(investor_id="inv_b", amount_inr=3_000_000, equity_bps=500),
            ),
        ),
    )
    assert r_b.accepted


def test_expired_withdrawn_rejected_accepted_offers_are_terminal() -> None:
    s = make_session()
    r1 = apply(
        s,
        ProposeOfferAction(
            offer_id="off_exp",
            contributions=(
                OfferContribution(investor_id="inv_a", amount_inr=2_000_000, equity_bps=500),
            ),
            expires_in_rounds=1,
        ),
    )
    assert r1.accepted
    # Round 1 -> Round 2 (still live, expires_after_round=2) -> Round 3 (expired!)
    r2 = apply(r1.state, AdvanceRoundAction())
    r3 = apply(r2.state, AdvanceRoundAction())
    assert r3.state.offers["off_exp"].status == OfferStatus.EXPIRED

    acc = apply(r3.state, AcceptOfferAction(offer_id="off_exp"))
    assert not acc.accepted
    assert acc.rejection is not None
    assert acc.rejection.code == RejectionCode.OFFER_NOT_LIVE

    # Withdrawn terminal check
    r4 = apply(
        s,
        ProposeOfferAction(
            offer_id="off_w",
            contributions=(
                OfferContribution(investor_id="inv_b", amount_inr=2_000_000, equity_bps=500),
            ),
        ),
    )
    w = apply(r4.state, WithdrawOfferAction(offer_id="off_w", investor_id="inv_b"))
    assert w.accepted
    assert w.state.offers["off_w"].status == OfferStatus.WITHDRAWN
    rej_after_w = apply(w.state, RejectOfferAction(offer_id="off_w"))
    assert not rej_after_w.accepted


def test_confidence_requires_evidence_and_is_bounded_per_round() -> None:
    s = make_session(conf_a=35)
    # Without evidence or resolved objection -> rejected
    bad = apply(
        s,
        AdjustConfidenceAction(
            investor_id="inv_a",
            delta=8,
            reason_kind="supported_evidence",
        ),
    )
    assert not bad.accepted
    assert bad.rejection is not None
    assert bad.rejection.code == RejectionCode.EVIDENCE_REQUIRED
    assert bad.state.investors["inv_a"].confidence == 35

    # Attach real evidence and resolve objection -> bounded to max_delta_up_per_round (12)
    ev = Evidence(
        id="ev1",
        source_type="doc",
        source_reference="deck.pdf",
        excerpt_locator="p.3",
        retrieval_timestamp="2026-12-12T00:00:00Z",
        provenance_hash="sha256:abc12345",
        reliability_class=ReliabilityClass.PRIMARY_DOC,
    )
    r_ev = apply(s, AttachEvidenceAction(evidence=ev))
    r_up = apply(
        r_ev.state,
        AdjustConfidenceAction(
            investor_id="inv_a",
            delta=25,
            reason_kind="supported_evidence",
            evidence_refs=("ev1",),
        ),
    )
    assert r_up.accepted
    assert r_up.state.investors["inv_a"].confidence == 47  # 35 + 12 max per round

    # Second positive bump in same round is rejected because round cap reached
    r_up2 = apply(
        r_up.state,
        AdjustConfidenceAction(
            investor_id="inv_a",
            delta=5,
            reason_kind="supported_evidence",
            evidence_refs=("ev1",),
        ),
    )
    assert not r_up2.accepted
    assert r_up2.rejection is not None
    assert r_up2.rejection.code == RejectionCode.CONFIDENCE_BOUND_EXCEEDED


def test_absence_of_evidence_yields_inconclusive_never_contradicted() -> None:
    s = make_session()
    r1 = apply(s, RegisterClaimAction(claim=Claim(id="C1", statement="10k daily active users")))
    ev = Evidence(
        id="ev_missing",
        source_type="search",
        source_reference="internal_kb",
        excerpt_locator="none",
        retrieval_timestamp="2026-12-12T00:00:00Z",
        provenance_hash="sha256:00000000",
        reliability_class=ReliabilityClass.UNVERIFIED,
    )
    r2 = apply(
        r1.state,
        AttachEvidenceAction(evidence=ev, target_claim_id="C1", support_kind="inconclusive"),
    )
    assert r2.accepted
    assert r2.state.claims["C1"].status == ClaimStatus.INCONCLUSIVE
    assert r2.state.claims["C1"].status != ClaimStatus.CONTRADICTED


def test_terminal_session_immutability_and_phase_rules() -> None:
    s = make_session()
    # Invalid phase jump onboarding -> negotiation must reject
    bad_phase = apply(s, AdvancePhaseAction(target_phase=SessionPhase.NEGOTIATION))
    assert not bad_phase.accepted
    assert bad_phase.rejection is not None
    assert bad_phase.rejection.code == RejectionCode.INVALID_PHASE_TRANSITION

    # Abandon session -> terminal ABANDONED
    ab = apply(s, AbandonSessionAction(reason="walked away"))
    assert ab.accepted
    assert ab.state.status == SessionStatus.ABANDONED

    # Any further mutation except verdict -> debrief rejects
    mut = apply(ab.state, RegisterClaimAction(claim=Claim(id="C99", statement="Too late")))
    assert not mut.accepted
    assert mut.rejection is not None
    assert mut.rejection.code == RejectionCode.SESSION_TERMINATED

    deb = apply(ab.state, AdvancePhaseAction(target_phase=SessionPhase.DEBRIEF))
    assert deb.accepted
    assert deb.state.phase == SessionPhase.DEBRIEF


def test_all_investors_leaving_terminates_in_no_deal() -> None:
    s = make_session()
    r1 = apply(s, EndInvestorParticipationAction(investor_id="inv_a"))
    assert r1.accepted
    assert r1.state.status == SessionStatus.ACTIVE
    r2 = apply(r1.state, EndInvestorParticipationAction(investor_id="inv_b"))
    assert r2.accepted
    assert r2.state.status == SessionStatus.NO_DEAL


def test_seeded_randomness_is_reproducible() -> None:
    s1 = make_session(seed=999)
    s2 = make_session(seed=999)
    d1 = apply(s1, DrawRandomAction(purpose="tiebreak", upper_bound=100))
    d2 = apply(s2, DrawRandomAction(purpose="tiebreak", upper_bound=100))
    assert d1.events[0].metadata["value"] == d2.events[0].metadata["value"]
    assert d1.state.rng_draws == 1


def test_resolve_objection_requires_evidence_or_concession() -> None:
    s = make_session()
    r1 = apply(
        s,
        OpenObjectionAction(
            objection=Objection(id="o1", investor_id="inv_a", summary="Need CAC")
        ),
    )
    bad = apply(
        r1.state,
        ResolveObjectionAction(objection_id="o1", new_state=ObjectionState.RESOLVED),
    )
    assert not bad.accepted
    assert bad.rejection is not None
    assert bad.rejection.code == RejectionCode.EVIDENCE_REQUIRED


def test_counter_offer_and_posture_labels() -> None:
    s = make_session(conf_a=35, conf_b=75)
    assert s.investors["inv_a"].posture() == InvestorPosture.SKEPTICAL
    assert s.investors["inv_b"].posture() == InvestorPosture.COMMITTED
    r1 = apply(
        s,
        ProposeOfferAction(
            offer_id="off_orig",
            contributions=(
                OfferContribution(investor_id="inv_b", amount_inr=5_000_000, equity_bps=1500),
            ),
        ),
    )
    assert r1.accepted
    c1 = apply(
        r1.state,
        CounterOfferAction(
            offer_id="off_counter",
            parent_offer_id="off_orig",
            contributions=(
                OfferContribution(investor_id="inv_b", amount_inr=5_000_000, equity_bps=1000),
            ),
            actor_id="founder",
        ),
    )
    assert c1.accepted
    assert c1.state.offers["off_orig"].status == OfferStatus.COUNTERED
    acc = apply(c1.state, AcceptOfferAction(offer_id="off_counter"))
    assert acc.accepted
    assert acc.state.status == SessionStatus.DEAL_CLOSED
    assert acc.state.total_equity_committed_bps == 1000
