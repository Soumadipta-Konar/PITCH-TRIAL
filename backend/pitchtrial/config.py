"""Central typed application settings loaded via Pydantic Settings.

All environment variables and defaults are declared here. Other modules must
not scatter os.environ lookups.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application runtime settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    pitchtrial_env: str = Field(default="development")
    pitchtrial_offline_mode: bool = Field(default=True)
    pitchtrial_log_level: str = Field(default="INFO")
    pitchtrial_cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )
    pitchtrial_sqlite_path: Path = Field(default=Path("data/runtime/pitchtrial.db"))
    pitchtrial_checkpoint_db_path: Path = Field(default=Path("data/runtime/checkpoints.db"))
    pitchtrial_simulation_config_path: Path = Field(default=Path("config/simulation.yaml"))
    pitchtrial_trace_path: Path = Field(default=Path("logs/traces.jsonl"))
    pitchtrial_repo_audit_root: Path = Field(default=Path("backend/tests/fixtures/repos"))
    langgraph_strict_msgpack: bool = Field(default=True)

    # Credit budgets (0 = blocked until explicitly approved by human)
    budget_groq: int = Field(default=0, ge=0)
    budget_featherless: int = Field(default=0, ge=0)
    budget_prune: int = Field(default=0, ge=0)
    budget_gnani: int = Field(default=0, ge=0)
    budget_adaption: int = Field(default=0, ge=0)

    # LLM backends
    ollama_base_url: str = Field(default="http://localhost:11434/v1")
    ollama_model: str = Field(default="qwen2.5:7b-instruct-q4_K_M")

    groq_api_key: SecretStr = Field(default=SecretStr(""))
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1")
    groq_model: str = Field(default="openai/gpt-oss-20b")

    featherless_api_key: SecretStr = Field(default=SecretStr(""))
    featherless_base_url: str = Field(default="https://api.featherless.ai/v1")
    featherless_model: str = Field(default="")

    prune_api_key: SecretStr = Field(default=SecretStr(""))
    prune_base_url: str = Field(default="https://api.withprune.com/v1")
    prune_model: str = Field(default="groq/qwen/qwen3.8-27b")

    # Feature flags (off by default)
    enable_predatory_negotiator: bool = Field(default=False)
    enable_voice_gnani: bool = Field(default=False)
    gnani_api_key: SecretStr = Field(default=SecretStr(""))
    gnani_stt_url: str = Field(default="https://api.vachana.ai/stt/v3")
    gnani_tts_url: str = Field(default="https://api.vachana.ai/api/v1/tts/inference")
    adaption_api_key: SecretStr = Field(default=SecretStr(""))
    adaption_base_url: str = Field(default="https://api.prod.adaptionlabs.ai")
    adaption_chat_model: str = Field(default="deepseek-v4.1-flash-1017")

    @field_validator("pitchtrial_cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(item).strip().rstrip("/") for item in parsed if str(item).strip()]
            return [part.strip().rstrip("/") for part in raw.split(",") if part.strip()]
        if isinstance(value, list):
            return [str(item).strip().rstrip("/") for item in value if str(item).strip()]
        return value

    @field_validator(
        "budget_groq",
        "budget_featherless",
        "budget_prune",
        "budget_gnani",
        "budget_adaption",
        mode="before",
    )
    @classmethod
    def _coerce_empty_budget(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return 0
        return value

    def secret_values(self) -> list[str]:
        """Return non-empty raw secret strings strictly for log redaction."""
        candidates = [
            self.groq_api_key.get_secret_value(),
            self.featherless_api_key.get_secret_value(),
            self.prune_api_key.get_secret_value(),
            self.gnani_api_key.get_secret_value(),
            self.adaption_api_key.get_secret_value(),
        ]
        return [val for val in candidates if val]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
