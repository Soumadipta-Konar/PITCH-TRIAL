"""Property-based tests guaranteeing engine invariants and replay fidelity."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from pitchtrial.engine import (
    Claim,
    Evidence,
    FounderProfile,
    InvestorState,
    InvestorStatus,
    Objection,
    ObjectionSeverity,
    ObjectionState,
    OfferContribution,
    OfferStatus,
    ReliabilityClass,
    SessionState,
    SimulationConfig,
    apply,
    create_session,
    replay,
)
from pitchtrial.engine.events import (
    AcceptOfferAction,
    AdjustConfidenceAction,
    AdvanceRoundAction,
    AttachEvidenceAction,
    EngineAction,
    EngineEvent,
    OpenObjectionAction,
    ProposeOfferAction,
    RegisterClaimAction,
    RejectOfferAction,
    ResolveObjectionAction,
    WithdrawOfferAction,
)
from pitchtrial.engine.models import LIVE_OFFER_STATUSES
from pitchtrial.engine.rules import pending_offer_exposure


def _assert_all_invariants(state: SessionState) -> None:
    assert 0 <= state.total_equity_committed_bps <= state.config.session.max_total_equity_bps
    assert state.total_equity_committed_bps < 10_000
    assert state.config.credibility.min_value <= state.founder_credibility <= 100

    accepted_offers = [o for o in state.offers.values() if o.status == OfferStatus.ACCEPTED]
    assert len(accepted_offers) <= 1

    for inv_id, inv in state.investors.items():
        assert 0 <= inv.confidence <= 100
        assert 0 <= inv.budget_remaining_inr <= inv.budget_total_inr
        assert inv.confidence_gain_this_round <= state.config.confidence.max_delta_up_per_round
        assert inv.confidence_loss_this_round <= state.config.confidence.max_delta_down_per_round
        pending = pending_offer_exposure(state, inv_id)
        assert pending <= inv.budget_remaining_inr

    for offer in state.offers.values():
        assert offer.amount_inr > 0
        assert 1 <= offer.equity_bps <= 9999
        if offer.status in LIVE_OFFER_STATUSES:
            for iid in offer.investor_ids:
                assert state.investors[iid].status == InvestorStatus.PARTICIPATING


@st.composite
def action_sequence_strategy(draw: st.DrawFn) -> list[EngineAction]:
    steps = draw(st.integers(min_value=1, max_value=30))
    actions: list[EngineAction] = []
    for i in range(steps):
        kind = draw(
            st.sampled_from(
                [
                    "advance_round",
                    "register_claim",
                    "attach_evidence",
                    "open_obj",
                    "resolve_obj",
                    "adjust_conf",
                    "propose_offer",
                    "accept_offer",
                    "reject_offer",
                    "withdraw_offer",
                ]
            )
        )
        inv = draw(st.sampled_from(["inv_a", "inv_b"]))
        if kind == "advance_round":
            actions.append(AdvanceRoundAction())
        elif kind == "register_claim":
            actions.append(
                RegisterClaimAction(claim=Claim(id=f"C{i}", statement=f"Statement {i}"))
            )
        elif kind == "attach_evidence":
            actions.append(
                AttachEvidenceAction(
                    evidence=Evidence(
                        id=f"E{i}",
                        source_type="doc",
                        source_reference="doc.pdf",
                        excerpt_locator=f"p.{i + 1}",
                        retrieval_timestamp="2026-12-12T00:00:00Z",
                        provenance_hash=f"sha256:{i:08d}",
                        reliability_class=ReliabilityClass.PRIMARY_DOC,
                    )
                )
            )
        elif kind == "open_obj":
            sev = draw(st.sampled_from(list(ObjectionSeverity)))
            actions.append(
                OpenObjectionAction(
                    objection=Objection(
                        id=f"O{i}", investor_id=inv, summary=f"Obj {i}", severity=sev
                    )
                )
            )
        elif kind == "resolve_obj":
            obj_idx = draw(st.integers(min_value=0, max_value=max(0, i - 1)))
            actions.append(
                ResolveObjectionAction(
                    objection_id=f"O{obj_idx}",
                    new_state=ObjectionState.RESOLVED,
                    concession_note="Addressed",
                )
            )
        elif kind == "adjust_conf":
            delta = draw(st.integers(min_value=-15, max_value=15))
            ev_idx = draw(st.integers(min_value=0, max_value=max(0, i - 1)))
            reason = "supported_evidence" if delta > 0 else "evasion"
            actions.append(
                AdjustConfidenceAction(
                    investor_id=inv,
                    delta=delta,
                    reason_kind=reason,
                    evidence_refs=(f"E{ev_idx}",) if delta > 0 else (),
                )
            )
        elif kind == "propose_offer":
            amt = draw(st.integers(min_value=100_000, max_value=12_000_000))
            eq = draw(st.integers(min_value=100, max_value=5500))
            actions.append(
                ProposeOfferAction(
                    offer_id=f"OFF{i}",
                    contributions=(
                        OfferContribution(investor_id=inv, amount_inr=amt, equity_bps=eq),
                    ),
                )
            )
        elif kind == "accept_offer":
            off_idx = draw(st.integers(min_value=0, max_value=max(0, i - 1)))
            actions.append(AcceptOfferAction(offer_id=f"OFF{off_idx}"))
        elif kind == "reject_offer":
            off_idx = draw(st.integers(min_value=0, max_value=max(0, i - 1)))
            actions.append(RejectOfferAction(offer_id=f"OFF{off_idx}"))
        else:
            off_idx = draw(st.integers(min_value=0, max_value=max(0, i - 1)))
            actions.append(WithdrawOfferAction(offer_id=f"OFF{off_idx}", investor_id=inv))
    return actions


@given(actions=action_sequence_strategy())
@settings(max_examples=75, deadline=None)
def test_random_action_sequences_preserve_invariants_and_replay(
    actions: list[EngineAction],
) -> None:
    founder = FounderProfile(
        startup_name="PropCo",
        summary="Property test startup",
        funding_ask_inr=10_000_000,
        equity_offered_bps=1000,
    )
    initial = create_session(
        session_id="prop-sess",
        founder=founder,
        investors=[
            InvestorState(
                id="inv_a",
                name="Inv A",
                role="Financial",
                public_persona="A",
                budget_total_inr=10_000_000,
                budget_remaining_inr=10_000_000,
                confidence=55,
            ),
            InvestorState(
                id="inv_b",
                name="Inv B",
                role="Technical",
                public_persona="B",
                budget_total_inr=10_000_000,
                budget_remaining_inr=10_000_000,
                confidence=62,
            ),
        ],
        config=SimulationConfig(),
    )

    state = initial
    events: list[EngineEvent] = []
    for action in actions:
        res = apply(state, action)
        _assert_all_invariants(res.state)
        if res.accepted:
            state = res.state
            events.extend(res.events)
        else:
            assert res.state == state

    replayed = replay(initial, events)
    assert replayed == state
