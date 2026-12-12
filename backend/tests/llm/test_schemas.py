"""Tests for InvestorTurnAction schemas and unsourced-evidence rejection."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from pitchtrial.llm.schemas import (
    AskQuestionAction,
    InvestorTurnEnvelope,
    ProposeOfferProposalAction,
)


def test_unsourced_factual_evidence_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AskQuestionAction(
            investor_id="fin_skeptic",
            message="Industry CAGR is 42%.",
            rationale="Checking growth.",
            presents_factual_evidence=True,
            cited_evidence_ids=(),
        )


def test_valid_tactical_bluff_and_offer_envelope() -> None:
    env = InvestorTurnEnvelope.model_validate(
        {
            "action": {
                "action_type": "propose_offer",
                "investor_id": "predatory_neg",
                "amount_inr": 15_000_000,
                "equity_bps": 2000,
                "message": "Take it today; I have another deal closing Friday.",
                "rationale": "Testing founder walk-away leverage.",
                "tactical_bluff": True,
                "cited_evidence_ids": [],
                "presents_factual_evidence": False,
            },
            "inferred_notes": ["Founder appeared eager for capital."],
        }
    )
    assert isinstance(env.action, ProposeOfferProposalAction)
    assert env.action.tactical_bluff is True
