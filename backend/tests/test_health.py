"""Health and readiness endpoint smoke tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from pitchtrial.config import Settings


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "pitchtrial-backend"
    assert body["simulation"] is True


def test_ready_endpoint(client: TestClient) -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["sqlite_dir_exists"] is True


def test_cors_origins_env_accepts_comma_separated_and_json(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv(
        "PITCHTRIAL_CORS_ORIGINS",
        "https://pitchtrial.vercel.app/, http://localhost:3000/",
    )
    cfg = Settings(_env_file=None)  # type: ignore[call-arg]
    assert cfg.pitchtrial_cors_origins == [
        "https://pitchtrial.vercel.app",
        "http://localhost:3000",
    ]

    monkeypatch.setenv("PITCHTRIAL_CORS_ORIGINS", '["https://app.example.com/"]')
    cfg_json = Settings(_env_file=None)  # type: ignore[call-arg]
    assert cfg_json.pitchtrial_cors_origins == ["https://app.example.com"]
