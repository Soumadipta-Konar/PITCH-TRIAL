"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pitchtrial.api.app import create_app
from pitchtrial.config import Settings


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Return isolated Settings pointing to a temporary SQLite directory."""
    return Settings(
        pitchtrial_env="test",
        pitchtrial_offline_mode=True,
        pitchtrial_sqlite_path=tmp_path / "pitchtrial.db",
        pitchtrial_checkpoint_db_path=tmp_path / "checkpoints.db",
    )


@pytest.fixture()
def client(test_settings: Settings) -> Iterator[TestClient]:
    """Return FastAPI TestClient using isolated test settings."""
    app = create_app(settings=test_settings, enable_qdrant=False)
    with TestClient(app) as tc:
        yield tc
    app.state.session_service.close()
