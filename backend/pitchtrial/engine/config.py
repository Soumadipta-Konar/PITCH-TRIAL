"""Simulation configuration schema and YAML loader (no network/DB)."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class DifficultyLevel(StrEnum):
    STANDARD = "standard"
    DEMANDING = "demanding"
    ADVERSARIAL = "adversarial"


class SessionRulesConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_rounds: int = Field(default=8, ge=1, le=50)
    max_total_equity_bps: int = Field(default=4900, ge=1, le=9999)
    max_commitments_per_investor_per_round: int = Field(default=1, ge=1, le=10)


class ConfidenceConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    min_value: int = Field(default=0, ge=0)
    max_value: int = Field(default=100, ge=1)
    initial_value: int = Field(default=35, ge=0, le=100)
    offer_threshold: int = Field(default=60, ge=0, le=100)
    max_delta_up_per_round: int = Field(default=12, ge=1, le=100)
    max_delta_down_per_round: int = Field(default=12, ge=1, le=100)
    gain_per_supported_evidence: int = Field(default=8, ge=1)
    gain_per_resolved_objection: int = Field(default=10, ge=1)
    gain_per_honest_correction: int = Field(default=5, ge=0)
    penalty_per_contradiction: int = Field(default=10, ge=0)
    penalty_per_evasion: int = Field(default=6, ge=0)

    @model_validator(mode="after")
    def _check_bounds(self) -> ConfidenceConfig:
        if self.min_value >= self.max_value:
            raise ValueError("confidence min_value must be < max_value")
        if not (self.min_value <= self.initial_value <= self.max_value):
            raise ValueError("confidence initial_value out of bounds")
        if not (self.min_value <= self.offer_threshold <= self.max_value):
            raise ValueError("confidence offer_threshold out of bounds")
        return self


class CredibilityConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    min_value: int = Field(default=0, ge=0)
    max_value: int = Field(default=100, ge=1)
    initial_value: int = Field(default=50, ge=0, le=100)
    penalty_unresolved_contradiction: int = Field(default=15, ge=0)
    penalty_first_overstatement: int = Field(default=8, ge=0)
    recovery_prompt_correction: int = Field(default=5, ge=0)
    penalty_manipulation_attempt: int = Field(default=5, ge=0)


class OffersConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    default_expiry_rounds: int = Field(default=2, ge=1, le=20)
    block_offer_on_critical_objection: bool = Field(default=True)


class DifficultyLevelParams(BaseModel):
    model_config = ConfigDict(frozen=True)

    offer_threshold_offset: int = Field(default=0, ge=-20, le=30)
    contradiction_penalty_multiplier_pct: int = Field(default=100, ge=50, le=300)


class DifficultyConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    levels: dict[DifficultyLevel, DifficultyLevelParams] = Field(
        default_factory=lambda: {
            DifficultyLevel.STANDARD: DifficultyLevelParams(
                offer_threshold_offset=0, contradiction_penalty_multiplier_pct=100
            ),
            DifficultyLevel.DEMANDING: DifficultyLevelParams(
                offer_threshold_offset=5, contradiction_penalty_multiplier_pct=120
            ),
            DifficultyLevel.ADVERSARIAL: DifficultyLevelParams(
                offer_threshold_offset=10, contradiction_penalty_multiplier_pct=135
            ),
        }
    )


class SimulationConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    session: SessionRulesConfig = Field(default_factory=SessionRulesConfig)
    confidence: ConfidenceConfig = Field(default_factory=ConfidenceConfig)
    credibility: CredibilityConfig = Field(default_factory=CredibilityConfig)
    offers: OffersConfig = Field(default_factory=OffersConfig)
    difficulty: DifficultyConfig = Field(default_factory=DifficultyConfig)

    def effective_offer_threshold(self, level: DifficultyLevel) -> int:
        """Return effective confidence threshold for offers, clamped within confidence max."""
        params = self.difficulty.levels.get(level, DifficultyLevelParams())
        raw = self.confidence.offer_threshold + params.offer_threshold_offset
        return min(self.confidence.max_value, max(self.confidence.min_value, raw))


def load_simulation_config(path: Path | str | None = None) -> SimulationConfig:
    """Load and validate simulation configuration from YAML, or return defaults."""
    if path is None:
        return SimulationConfig()
    cfg_path = Path(path)
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return SimulationConfig.model_validate(raw)
