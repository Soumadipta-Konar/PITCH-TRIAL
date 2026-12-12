"""Pure offer lifecycle, budget, equity cap, and joint-offer validation handlers."""

from __future__ import annotations

from pitchtrial.engine.events import (
    AcceptOfferAction,
    CounterOfferAction,
    EngineResult,
    ProposeOfferAction,
    RejectionCode,
    RejectOfferAction,
    WithdrawOfferAction,
)
from pitchtrial.engine.models import (
    LIVE_OFFER_STATUSES,
    InvestorStatus,
    Offer,
    OfferContribution,
    OfferStatus,
    SessionPhase,
    SessionState,
    SessionStatus,
)
from pitchtrial.engine.rules import (
    accept,
    has_critical_open_objection,
    pending_offer_exposure,
    reject,
)


def _validate_offer_terms_and_budgets(
    state: SessionState,
    contributions: tuple[OfferContribution, ...],
    exclude_offer_id: str | None = None,
    require_investor_readiness: bool = True,
) -> tuple[RejectionCode, str] | None:
    """Validate single or joint offer contributions all-or-nothing."""
    if not contributions:
        return (RejectionCode.INVALID_OFFER_TERMS, "Offer must include at least one contributor.")
    seen_ids: set[str] = set()
    total_equity = 0
    threshold = state.config.effective_offer_threshold(state.difficulty)

    for contrib in contributions:
        if contrib.investor_id in seen_ids:
            return (
                RejectionCode.INVALID_OFFER_TERMS,
                f"Duplicate contributor {contrib.investor_id} in offer.",
            )
        seen_ids.add(contrib.investor_id)

        investor = state.investors.get(contrib.investor_id)
        if investor is None:
            return (
                RejectionCode.INVALID_ENTITY,
                f"Investor {contrib.investor_id} not found.",
            )
        if investor.status != InvestorStatus.PARTICIPATING:
            return (
                RejectionCode.INVESTOR_NOT_PARTICIPATING,
                f"Investor {contrib.investor_id} is no longer participating.",
            )
        if require_investor_readiness:
            if (
                state.config.offers.block_offer_on_critical_objection
                and has_critical_open_objection(state, investor.id)
            ):
                return (
                    RejectionCode.CRITICAL_OBJECTION_BLOCK,
                    f"Investor {investor.id} has an open critical objection.",
                )
            if investor.confidence < threshold:
                return (
                    RejectionCode.LOW_CONFIDENCE,
                    f"Investor {investor.id} confidence ({investor.confidence}) "
                    f"is below threshold ({threshold}).",
                )

        existing_pending = pending_offer_exposure(
            state, investor.id, exclude_offer_id=exclude_offer_id
        )
        if existing_pending + contrib.amount_inr > investor.budget_remaining_inr:
            return (
                RejectionCode.BUDGET_EXCEEDED,
                f"Investor {investor.id} budget exceeded: pending {existing_pending} + "
                f"{contrib.amount_inr} > {investor.budget_remaining_inr}.",
            )
        total_equity += contrib.equity_bps

    if total_equity < 1 or total_equity > 9999:
        return (
            RejectionCode.INVALID_OFFER_TERMS,
            f"Total offer equity {total_equity} bps must be between 1 and 9999.",
        )
    if state.total_equity_committed_bps + total_equity > state.config.session.max_total_equity_bps:
        return (
            RejectionCode.EQUITY_CAP_EXCEEDED,
            f"Committed + offered equity exceeds cap of "
            f"{state.config.session.max_total_equity_bps} bps.",
        )
    return None


def handle_propose_offer(state: SessionState, action: ProposeOfferAction) -> EngineResult:
    if action.offer_id in state.offers:
        return reject(
            state, RejectionCode.DUPLICATE_ENTITY, f"Offer {action.offer_id} already exists."
        )

    if action.parent_offer_id is not None:
        parent = state.offers.get(action.parent_offer_id)
        if parent is None:
            return reject(
                state,
                RejectionCode.INVALID_ENTITY,
                f"Parent offer {action.parent_offer_id} not found.",
            )
        if parent.status not in LIVE_OFFER_STATUSES:
            return reject(
                state,
                RejectionCode.OFFER_NOT_LIVE,
                f"Parent offer {action.parent_offer_id} is terminal ({parent.status}).",
            )

    # Check per-round commitment slot limit for every participating investor.
    max_per_round = state.config.session.max_commitments_per_investor_per_round
    for contrib in action.contributions:
        inv = state.investors.get(contrib.investor_id)
        if inv is not None and inv.offers_created_by_round.get(state.round, 0) >= max_per_round:
            return reject(
                state,
                RejectionCode.ROUND_COMMITMENT_LIMIT,
                f"Investor {inv.id} reached round {state.round} offer commitment limit.",
            )

    err = _validate_offer_terms_and_budgets(
        state,
        action.contributions,
        exclude_offer_id=action.parent_offer_id,
        require_investor_readiness=True,
    )
    if err is not None:
        return reject(state, err[0], err[1])

    expiry_delta = (
        action.expires_in_rounds
        if action.expires_in_rounds is not None
        else state.config.offers.default_expiry_rounds
    )
    offer = Offer(
        id=action.offer_id,
        investor_ids=tuple(c.investor_id for c in action.contributions),
        contributions=action.contributions,
        amount_inr=sum(c.amount_inr for c in action.contributions),
        equity_bps=sum(c.equity_bps for c in action.contributions),
        conditions=action.conditions,
        status=OfferStatus.PROPOSED,
        created_round=state.round,
        expires_after_round=state.round + expiry_delta,
        parent_offer_id=action.parent_offer_id,
        proposed_by="investor",
    )

    new_offers = dict(state.offers)
    if action.parent_offer_id is not None:
        parent = new_offers[action.parent_offer_id]
        new_offers[parent.id] = parent.model_copy(update={"status": OfferStatus.COUNTERED})
    new_offers[offer.id] = offer

    new_investors = dict(state.investors)
    for contrib in action.contributions:
        inv = new_investors[contrib.investor_id]
        counts = dict(inv.offers_created_by_round)
        counts[state.round] = counts.get(state.round, 0) + 1
        new_investors[inv.id] = inv.model_copy(update={"offers_created_by_round": counts})

    return accept(
        state.model_copy(update={"offers": new_offers, "investors": new_investors}),
        "offer_proposed",
        action,
        metadata={"implied_valuation_inr": offer.implied_post_money_valuation_inr},
    )


def handle_counter_offer(state: SessionState, action: CounterOfferAction) -> EngineResult:
    if action.offer_id in state.offers:
        return reject(
            state, RejectionCode.DUPLICATE_ENTITY, f"Offer {action.offer_id} already exists."
        )
    parent = state.offers.get(action.parent_offer_id)
    if parent is None:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            f"Parent offer {action.parent_offer_id} not found.",
        )
    if parent.status not in LIVE_OFFER_STATUSES:
        return reject(
            state,
            RejectionCode.OFFER_NOT_LIVE,
            f"Offer {action.parent_offer_id} is not live ({parent.status}).",
        )
    if state.round > parent.expires_after_round:
        return reject(
            state,
            RejectionCode.OFFER_EXPIRED,
            f"Offer {action.parent_offer_id} expired after round {parent.expires_after_round}.",
        )

    # Founder counter-offers don't require investor readiness check upfront,
    # but still enforce positive integers, equity caps, participating status, and budgets.
    err = _validate_offer_terms_and_budgets(
        state,
        action.contributions,
        exclude_offer_id=parent.id,
        require_investor_readiness=(action.actor_id != "founder"),
    )
    if err is not None:
        return reject(state, err[0], err[1])

    expiry_delta = (
        action.expires_in_rounds
        if action.expires_in_rounds is not None
        else state.config.offers.default_expiry_rounds
    )
    counter = Offer(
        id=action.offer_id,
        investor_ids=tuple(c.investor_id for c in action.contributions),
        contributions=action.contributions,
        amount_inr=sum(c.amount_inr for c in action.contributions),
        equity_bps=sum(c.equity_bps for c in action.contributions),
        conditions=action.conditions,
        status=OfferStatus.PROPOSED,
        created_round=state.round,
        expires_after_round=state.round + expiry_delta,
        parent_offer_id=parent.id,
        proposed_by=action.actor_id,
    )

    new_offers = dict(state.offers)
    new_offers[parent.id] = parent.model_copy(update={"status": OfferStatus.COUNTERED})
    new_offers[counter.id] = counter
    return accept(
        state.model_copy(update={"offers": new_offers}),
        "offer_countered",
        action,
    )


def handle_accept_offer(state: SessionState, action: AcceptOfferAction) -> EngineResult:
    offer = state.offers.get(action.offer_id)
    if offer is None:
        return reject(state, RejectionCode.INVALID_ENTITY, f"Offer {action.offer_id} not found.")
    if offer.status not in LIVE_OFFER_STATUSES:
        return reject(
            state,
            RejectionCode.OFFER_NOT_LIVE,
            f"Offer {offer.id} cannot be accepted in status {offer.status}.",
        )
    if state.round > offer.expires_after_round:
        return reject(
            state,
            RejectionCode.OFFER_EXPIRED,
            f"Offer {offer.id} expired after round {offer.expires_after_round}.",
        )
    if any(o.status == OfferStatus.ACCEPTED for o in state.offers.values()):
        return reject(
            state,
            RejectionCode.CONFLICTING_DEAL,
            "Another deal has already been accepted in this session.",
        )

    # All-or-nothing verification for every participant.
    for contrib in offer.contributions:
        inv = state.investors.get(contrib.investor_id)
        if inv is None or inv.status != InvestorStatus.PARTICIPATING:
            return reject(
                state,
                RejectionCode.INVESTOR_NOT_PARTICIPATING,
                f"Investor {contrib.investor_id} is no longer participating.",
            )
        if contrib.amount_inr > inv.budget_remaining_inr:
            return reject(
                state,
                RejectionCode.BUDGET_EXCEEDED,
                f"Investor {inv.id} lacks remaining budget for this offer.",
            )

    new_total_equity = state.total_equity_committed_bps + offer.equity_bps
    if new_total_equity > state.config.session.max_total_equity_bps or new_total_equity >= 10_000:
        return reject(
            state,
            RejectionCode.EQUITY_CAP_EXCEEDED,
            f"Accepting offer would exceed equity cap ({new_total_equity} bps).",
        )

    new_investors = dict(state.investors)
    for contrib in offer.contributions:
        inv = new_investors[contrib.investor_id]
        new_investors[inv.id] = inv.model_copy(
            update={"budget_remaining_inr": inv.budget_remaining_inr - contrib.amount_inr}
        )

    new_offers = dict(state.offers)
    new_offers[offer.id] = offer.model_copy(update={"status": OfferStatus.ACCEPTED})
    # Close all other open offers once a deal closes.
    for oid, other in list(new_offers.items()):
        if oid != offer.id and other.status in LIVE_OFFER_STATUSES:
            new_offers[oid] = other.model_copy(update={"status": OfferStatus.REJECTED})

    new_state = state.model_copy(
        update={
            "offers": new_offers,
            "investors": new_investors,
            "total_equity_committed_bps": new_total_equity,
            "status": SessionStatus.DEAL_CLOSED,
            "phase": SessionPhase.VERDICT,
            "verdict_reason": f"Deal closed on offer {offer.id} for {offer.amount_inr} INR "
            f"at {offer.equity_bps} bps.",
        }
    )
    return accept(new_state, "offer_accepted", action)


def handle_reject_offer(state: SessionState, action: RejectOfferAction) -> EngineResult:
    offer = state.offers.get(action.offer_id)
    if offer is None:
        return reject(state, RejectionCode.INVALID_ENTITY, f"Offer {action.offer_id} not found.")
    if offer.status not in LIVE_OFFER_STATUSES:
        return reject(
            state,
            RejectionCode.OFFER_NOT_LIVE,
            f"Offer {offer.id} is already terminal ({offer.status}).",
        )
    new_offers = dict(state.offers)
    new_offers[offer.id] = offer.model_copy(update={"status": OfferStatus.REJECTED})
    return accept(state.model_copy(update={"offers": new_offers}), "offer_rejected", action)


def handle_withdraw_offer(state: SessionState, action: WithdrawOfferAction) -> EngineResult:
    offer = state.offers.get(action.offer_id)
    if offer is None:
        return reject(state, RejectionCode.INVALID_ENTITY, f"Offer {action.offer_id} not found.")
    if offer.status not in LIVE_OFFER_STATUSES:
        return reject(
            state,
            RejectionCode.OFFER_NOT_LIVE,
            f"Offer {offer.id} is already terminal ({offer.status}).",
        )
    if action.investor_id not in offer.investor_ids:
        return reject(
            state,
            RejectionCode.INVALID_ENTITY,
            f"Investor {action.investor_id} is not a party to offer {offer.id}.",
        )
    new_offers = dict(state.offers)
    new_offers[offer.id] = offer.model_copy(update={"status": OfferStatus.WITHDRAWN})
    return accept(state.model_copy(update={"offers": new_offers}), "offer_withdrawn", action)
