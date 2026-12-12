"""Immutable Pydantic v2 domain models for the deterministic negotiation engine."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pitchtrial.engine.config import DifficultyLevel, SimulationConfig


class SessionPhase(StrEnum):
    ONBOARDING = "onboarding"
    OPENING_PITCH = "opening_pitch"
    INVESTOR_ASSESSMENT = "investor_assessment"
    CROSS_EXAMINATION = "cross_examination"
    FOUNDER_DEFENSE = "founder_defense"
    INVESTOR_DELIBERATION = "investor_deliberation"
    NEGOTIATION = "negotiation"
    VERDICT = "verdict"
    DEBRIEF = "debrief"


class SessionStatus(StrEnum):
    ACTIVE = "active"
    DEAL_CLOSED = "deal_closed"
    NO_DEAL = "no_deal"
    ABANDONED = "abandoned"


class InvestorStatus(StrEnum):
    PARTICIPATING = "participating"
    WITHDRAWN = "withdrawn"
    REJECTED = "rejected"


class InvestorPosture(StrEnum):
    SKEPTICAL = "skeptical"
    WAVERING = "wavering"
    LEANING_IN = "leaning_in"
    COMMITTED = "committed"
    WITHDRAWN = "withdrawn"


class ClaimStatus(StrEnum):
    UNVERIFIED = "unverified"
    SUPPORTED = "supported"
    PARTIALLY_SUPPORTED = "partially_supported"
    CONTRADICTED = "contradicted"
    INCONCLUSIVE = "inconclusive"
    CORRECTED_BY_FOUNDER = "corrected_by_founder"


class ReliabilityClass(StrEnum):
    PRIMARY_DOC = "primary_doc"
    CURATED_PUBLIC = "curated_public"
    REPO_STATIC = "repo_static"
    FOUNDER_STATEMENT = "founder_statement"
    UNVERIFIED = "unverified"


class ObjectionSeverity(StrEnum):
    MINOR = "minor"
    MAJOR = "major"
    CRITICAL = "critical"


class ObjectionState(StrEnum):
    OPEN = "open"
    ADDRESSED = "addressed"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class OfferStatus(StrEnum):
    PROPOSED = "proposed"
    COUNTERED = "countered"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    EXPIRED = "expired"


TERMINAL_SESSION_STATUSES: frozenset[SessionStatus] = frozenset(
    {SessionStatus.DEAL_CLOSED, SessionStatus.NO_DEAL, SessionStatus.ABANDONED}
)
TERMINAL_OFFER_STATUSES: frozenset[OfferStatus] = frozenset(
    {OfferStatus.ACCEPTED, OfferStatus.REJECTED, OfferStatus.WITHDRAWN, OfferStatus.EXPIRED}
)
LIVE_OFFER_STATUSES: frozenset[OfferStatus] = frozenset(
    {OfferStatus.PROPOSED, OfferStatus.COUNTERED}
)


class FounderProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    startup_name: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=2000)
    funding_ask_inr: int = Field(gt=0)
    equity_offered_bps: int = Field(ge=1, le=9999)
    stage: str = Field(default="seed", min_length=1, max_length=60)
    authorized_repo: str | None = Field(default=None, max_length=300)

    @property
    def implied_post_money_valuation_inr(self) -> int:
        return (self.funding_ask_inr * 10_000) // self.equity_offered_bps


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=64)
    source_type: str = Field(min_length=1, max_length=64)
    source_reference: str = Field(min_length=1, max_length=500)
    excerpt_locator: str = Field(min_length=1, max_length=200)
    retrieval_timestamp: str = Field(min_length=1, max_length=64)
    provenance_hash: str = Field(min_length=8, max_length=128)
    reliability_class: ReliabilityClass
    summary: str = Field(default="", max_length=1000)


class Claim(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=64)
    statement: str = Field(min_length=1, max_length=1000)
    metric: str | None = Field(default=None, max_length=100)
    normalized_annual_inr: int | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=40)
    period: str | None = Field(default=None, max_length=40)
    status: ClaimStatus = Field(default=ClaimStatus.UNVERIFIED)
    evidence_refs: tuple[str, ...] = Field(default=())
    contradicts_claim_ids: tuple[str, ...] = Field(default=())
    round_made: int = Field(default=1, ge=1)


class Objection(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=64)
    investor_id: str = Field(min_length=1, max_length=64)
    target_claim_id: str | None = Field(default=None, max_length=64)
    summary: str = Field(min_length=1, max_length=500)
    severity: ObjectionSeverity = Field(default=ObjectionSeverity.MAJOR)
    state: ObjectionState = Field(default=ObjectionState.OPEN)
    resolution_evidence_refs: tuple[str, ...] = Field(default=())
    round_opened: int = Field(default=1, ge=1)


class OfferContribution(BaseModel):
    model_config = ConfigDict(frozen=True)

    investor_id: str = Field(min_length=1, max_length=64)
    amount_inr: int = Field(gt=0)
    equity_bps: int = Field(ge=1, le=9999)


class Offer(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=64)
    investor_ids: tuple[str, ...] = Field(min_length=1)
    contributions: tuple[OfferContribution, ...] = Field(min_length=1)
    amount_inr: int = Field(gt=0)
    equity_bps: int = Field(ge=1, le=9999)
    conditions: tuple[str, ...] = Field(default=())
    status: OfferStatus = Field(default=OfferStatus.PROPOSED)
    created_round: int = Field(ge=1)
    expires_after_round: int = Field(ge=1)
    parent_offer_id: str | None = Field(default=None, max_length=64)
    proposed_by: str = Field(default="investor", max_length=64)

    @model_validator(mode="after")
    def _validate_totals(self) -> Offer:
        if len(set(self.investor_ids)) != len(self.investor_ids):
            raise ValueError("investor_ids must be unique within an offer")
        contrib_ids = tuple(c.investor_id for c in self.contributions)
        if set(contrib_ids) != set(self.investor_ids) or len(contrib_ids) != len(
            self.investor_ids
        ):
            raise ValueError("contributions must match investor_ids 1:1")
        if sum(c.amount_inr for c in self.contributions) != self.amount_inr:
            raise ValueError("sum of contribution amounts must equal amount_inr")
        if sum(c.equity_bps for c in self.contributions) != self.equity_bps:
            raise ValueError("sum of contribution equity_bps must equal equity_bps")
        if self.expires_after_round < self.created_round:
            raise ValueError("expires_after_round cannot precede created_round")
        return self

    @property
    def implied_post_money_valuation_inr(self) -> int:
        return (self.amount_inr * 10_000) // self.equity_bps


class InvestorState(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=120)
    public_persona: str = Field(min_length=1, max_length=1000)
    private_objectives: dict[str, object] = Field(default_factory=dict)
    budget_total_inr: int = Field(gt=0)
    budget_remaining_inr: int = Field(ge=0)
    risk_tolerance: str = Field(default="moderate", min_length=1, max_length=40)
    confidence: int = Field(default=35, ge=0, le=100)
    status: InvestorStatus = Field(default=InvestorStatus.PARTICIPATING)
    concessions_made: tuple[str, ...] = Field(default=())
    offers_created_by_round: dict[int, int] = Field(default_factory=dict)
    confidence_gain_this_round: int = Field(default=0, ge=0)
    confidence_loss_this_round: int = Field(default=0, ge=0)

    def posture(self, offer_threshold: int = 60) -> InvestorPosture:
        """Compute qualitative posture visible to the founder (never exposes raw confidence)."""
        if self.status != InvestorStatus.PARTICIPATING:
            return InvestorPosture.WITHDRAWN
        if self.confidence >= offer_threshold + 15:
            return InvestorPosture.COMMITTED
        if self.confidence >= offer_threshold:
            return InvestorPosture.LEANING_IN
        if self.confidence >= 45:
            return InvestorPosture.WAVERING
        return InvestorPosture.SKEPTICAL


class SessionState(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=64)
    phase: SessionPhase = Field(default=SessionPhase.ONBOARDING)
    round: int = Field(default=1, ge=1)
    max_rounds: int = Field(default=8, ge=1)
    status: SessionStatus = Field(default=SessionStatus.ACTIVE)
    difficulty: DifficultyLevel = Field(default=DifficultyLevel.STANDARD)
    seed: int = Field(default=42)
    rng_draws: int = Field(default=0, ge=0)
    founder: FounderProfile
    founder_credibility: int = Field(default=50, ge=0, le=100)
    config: SimulationConfig
    investors: dict[str, InvestorState]
    claims: dict[str, Claim] = Field(default_factory=dict)
    evidence: dict[str, Evidence] = Field(default_factory=dict)
    objections: dict[str, Objection] = Field(default_factory=dict)
    offers: dict[str, Offer] = Field(default_factory=dict)
    total_equity_committed_bps: int = Field(default=0, ge=0, le=10_000)
    manipulation_attempts: tuple[str, ...] = Field(default=())
    verdict_reason: str = Field(default="")
    event_count: int = Field(default=0, ge=0)
