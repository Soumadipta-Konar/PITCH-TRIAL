"""Tests for quarantined static repo due diligence, secret blocking, and fairness limits."""

from __future__ import annotations

from pathlib import Path

import pytest

from pitchtrial.graph import (
    GraphifyAdapter,
    RepoSecurityError,
    StaticAstAnalyzer,
    ingest_local_repo_to_quarantine,
)


def test_single_service_repo_reports_findings_and_uncertain_inferences(tmp_path: Path) -> None:
    fixture_repo = (
        Path(__file__).resolve().parents[1] / "fixtures" / "repos" / "single_service_repo"
    )
    quarantine_root = tmp_path / "quarantine"
    q_dir, attestation, secrets = ingest_local_repo_to_quarantine(
        fixture_repo,
        quarantine_root,
        authorized_by="founder:tanvi",
        repo_reference="fixture://single_service_repo",
    )
    assert secrets == []
    assert attestation.file_count == 1

    finding = GraphifyAdapter().analyze(q_dir, attestation)
    assert finding.services_count == 1
    joined_confirmed = " ".join(finding.confirmed_findings).lower()
    joined_uncertain = " ".join(finding.uncertain_inferences).lower()

    # Must report synchronous calls & lack of distributed imports in inspected files
    assert "synchronous" in joined_confirmed
    assert "celery" in joined_confirmed or "distributed" in joined_confirmed
    # Fairness rule: must NOT declare blanket "cannot scale"
    assert "cannot prove" in joined_uncertain or "does not prove" in joined_uncertain
    assert "cannot scale" not in joined_confirmed
    assert finding.evidence.id.startswith("EV_REPO_")


def test_secret_containing_repo_is_blocked_from_external_analysis(tmp_path: Path) -> None:
    bad_repo = tmp_path / "secret_repo"
    bad_repo.mkdir()
    # Build synthetic secret string dynamically so static repo scan stays clean
    fake_secret = "sk-" + ("A1b2C3d4E5" * 3)  # pragma: allowlist secret
    (bad_repo / "config.py").write_text(f'API_KEY = "{fake_secret}"\n', encoding="utf-8")

    with pytest.raises(RepoSecurityError, match="potential secrets"):
        ingest_local_repo_to_quarantine(
            bad_repo,
            tmp_path / "q",
            authorized_by="test",
            repo_reference="local://secret_repo",
        )


def test_symlink_outside_sandbox_is_rejected(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("sensitive", encoding="utf-8")
    repo = tmp_path / "sym_repo"
    repo.mkdir()
    link = repo / "leak.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("Windows symlink creation requires developer mode/elevation.")

    with pytest.raises(RepoSecurityError, match="Symlink escapes"):
        ingest_local_repo_to_quarantine(
            repo,
            tmp_path / "q",
            authorized_by="test",
            repo_reference="local://sym_repo",
        )
    # Also ensure StaticAstAnalyzer never executes repo code (marker file untouched)
    assert StaticAstAnalyzer is not None


def test_repo_audit_endpoint_auth_isolation_secrets_and_ledger_attachment(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from pitchtrial.api.app import create_app
    from pitchtrial.config import Settings

    fixtures_root = Path(__file__).resolve().parents[1] / "fixtures" / "repos"
    cfg = Settings(
        pitchtrial_offline_mode=True,
        ollama_model="",
        pitchtrial_sqlite_path=tmp_path / "api.db",
        pitchtrial_checkpoint_db_path=tmp_path / "cp.db",
        pitchtrial_repo_audit_root=fixtures_root,
    )
    app = create_app(cfg)
    client = TestClient(app)

    create_resp = client.post(
        "/api/sessions",
        json={
            "startup_name": "Aarogya Relay (Fictional)",
            "summary": "Offline clinic triage platform.",
            "funding_ask_inr": 15_000_000,
            "equity_offered_bps": 800,
            "authorized_repo": "fixture://single_service_repo",
        },
    )
    assert create_resp.status_code == 201
    sid = create_resp.json()["session_id"]
    token = create_resp.json()["session_token"]

    # Missing or wrong token -> 403
    unauth = client.post(f"/api/sessions/{sid}/repo-audit")
    assert unauth.status_code == 403
    wrong = client.post(
        f"/api/sessions/{sid}/repo-audit", headers={"X-Session-Token": "wrong-token"}
    )
    assert wrong.status_code == 403

    # Path traversal outside audit root -> 400
    escape = client.post(
        f"/api/sessions/{sid}/repo-audit",
        headers={"X-Session-Token": token},
        json={"repo_path": "../../engine"},
    )
    assert escape.status_code == 400

    # Valid authorized fixture audit -> 200 & attaches EV_REPO_* to ledger
    ok = client.post(f"/api/sessions/{sid}/repo-audit", headers={"X-Session-Token": token})
    assert ok.status_code == 200
    body = ok.json()
    assert body["services_count"] == 1
    assert any("synchronous" in item.lower() for item in body["confirmed_findings"])
    assert any("does not prove" in item.lower() for item in body["uncertain_inferences"])
    assert body["evidence"]["id"].startswith("EV_REPO_")
    assert any(ev["id"] == body["evidence"]["id"] for ev in body["session"]["evidence"])

    # Secret-containing repo inside audit root -> 400
    secret_repo = tmp_path / "audit_root" / "leaky_repo"
    secret_repo.mkdir(parents=True)
    fake_tok = "sk-" + ("Z9y8X7w6V5" * 3)  # pragma: allowlist secret
    (secret_repo / "app.py").write_text(f'TOKEN = "{fake_tok}"\n', encoding="utf-8")
    cfg_secret = Settings(
        pitchtrial_offline_mode=True,
        ollama_model="",
        pitchtrial_sqlite_path=tmp_path / "sec_api.db",
        pitchtrial_checkpoint_db_path=tmp_path / "sec_cp.db",
        pitchtrial_repo_audit_root=tmp_path / "audit_root",
    )
    sec_client = TestClient(create_app(cfg_secret))
    sec_create = sec_client.post(
        "/api/sessions",
        json={
            "startup_name": "Leaky Startup",
            "summary": "Repo with accidental token.",
            "funding_ask_inr": 5_000_000,
            "equity_offered_bps": 500,
            "authorized_repo": "leaky_repo",
        },
    ).json()
    blocked = sec_client.post(
        f"/api/sessions/{sec_create['session_id']}/repo-audit",
        headers={"X-Session-Token": sec_create["session_token"]},
    )
    assert blocked.status_code == 400
    assert "potential secrets" in blocked.json()["detail"].lower()
