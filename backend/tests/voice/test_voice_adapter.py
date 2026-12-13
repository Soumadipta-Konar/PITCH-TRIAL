"""Tests for Stage 08 GnaniVoiceAdapter, CreditGuard blocks, and text fallbacks."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from pitchtrial.api.app import create_app
from pitchtrial.config import Settings
from pitchtrial.llm.guard import CreditGuard
from pitchtrial.llm.router import ProviderRouter
from pitchtrial.voice import SYNTHETIC_INVESTOR_VOICES, GnaniVoiceAdapter


def test_voice_disabled_by_default_falls_back_to_text() -> None:
    guard = CreditGuard(offline_mode=False, budgets={"gnani": 5000})
    adapter = GnaniVoiceAdapter(
        enabled=False, api_key="dummy", guard=guard  # pragma: allowlist secret
    )
    stt = adapter.transcribe(b"RIFF...", text_alternative="Monthly revenue is 5 lakh.")
    assert not stt.used_voice_provider
    assert stt.text == "Monthly revenue is 5 lakh."

    tts = adapter.synthesize("Show bank statements.", investor_id="fin_skeptic")
    assert not tts.used_voice_provider
    assert tts.audio_bytes is None
    assert tts.text_fallback == "Show bank statements."


def test_voice_respects_credit_guard_and_network_failures() -> None:
    guard_zero = CreditGuard(offline_mode=False, budgets={"gnani": 0})
    blocked = GnaniVoiceAdapter(
        enabled=True, api_key="dummy", guard=guard_zero  # pragma: allowlist secret
    )
    res_blocked = blocked.synthesize("Hello", investor_id="tech_skeptic")
    assert not res_blocked.used_voice_provider
    assert "budget=0" in (res_blocked.fallback_reason or "")

    def broken(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network down")

    guard_ok = CreditGuard(offline_mode=False, budgets={"gnani": 5000})
    failing = GnaniVoiceAdapter(
        enabled=True,
        api_key="dummy",  # pragma: allowlist secret
        guard=guard_ok,
        transport=httpx.MockTransport(broken),
    )
    stt = failing.transcribe(b"RIFF1234", text_alternative="Typed fallback")
    assert not stt.used_voice_provider
    assert stt.text == "Typed fallback"


def test_voice_mock_transport_round_trip_and_distinct_synthetic_voices() -> None:
    seen_voices: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("X-API-Key-ID") == "dummy"
        if request.url.path.endswith("/stt/v3"):
            body_bytes = request.read()
            assert b"audio_file" in body_bytes
            assert b"language_code" in body_bytes
            return httpx.Response(200, json={"transcript": "We have 14 clinic pilots."})
        payload = request.read().decode("utf-8")
        seen_voices.append(payload)
        return httpx.Response(200, content=b"RIFFFAKEWAV", headers={"content-type": "audio/wav"})

    guard = CreditGuard(offline_mode=False, budgets={"gnani": 10000})
    adapter = GnaniVoiceAdapter(
        enabled=True,
        api_key="dummy",  # pragma: allowlist secret
        guard=guard,
        transport=httpx.MockTransport(handler),
    )
    stt = adapter.transcribe(b"RIFFWAVDATA")
    assert stt.used_voice_provider
    assert stt.text == "We have 14 clinic pilots."

    tts_fin = adapter.synthesize("Reconcile revenue.", investor_id="fin_skeptic")
    tts_tech = adapter.synthesize("Explain architecture.", investor_id="tech_skeptic")
    assert tts_fin.used_voice_provider and tts_fin.audio_bytes == b"RIFFFAKEWAV"
    assert tts_tech.used_voice_provider and tts_tech.audio_bytes == b"RIFFFAKEWAV"
    assert SYNTHETIC_INVESTOR_VOICES["fin_skeptic"]["voice"] in seen_voices[0]
    assert SYNTHETIC_INVESTOR_VOICES["tech_skeptic"]["voice"] in seen_voices[1]


def test_voice_api_routes_enforce_ownership_and_return_clean_fallbacks(tmp_path: Path) -> None:
    settings = Settings(
        pitchtrial_offline_mode=True,
        pitchtrial_sqlite_path=tmp_path / "app.db",
        pitchtrial_checkpoint_db_path=tmp_path / "chk.db",
        pitchtrial_trace_path=tmp_path / "traces.jsonl",
        enable_voice_gnani=False,
        budget_gnani=0,
    )
    app = create_app(
        settings=settings,
        router=ProviderRouter([], CreditGuard.from_settings(settings)),
        enable_qdrant=False,
    )
    with TestClient(app) as client:
        st = client.get("/api/voice/status")
        assert st.status_code == 200
        assert st.json()["gnani_enabled"] is False
        assert st.json()["budget_remaining_units"] == 0

        created = client.post(
            "/api/sessions",
            json={
                "startup_name": "Voice Demo (Fictional)",
                "summary": "Clinical triage assistant.",
                "funding_ask_inr": 10_000_000,
                "equity_offered_bps": 1000,
            },
        )
        assert created.status_code == 201
        sid = created.json()["session_id"]
        token = created.json()["session_token"]

        unauth = client.post(
            f"/api/sessions/{sid}/voice/synthesize",
            json={"text": "Hello", "investor_id": "fin_skeptic"},
        )
        assert unauth.status_code in {401, 403}

        synth = client.post(
            f"/api/sessions/{sid}/voice/synthesize",
            headers={"X-Session-Token": token},
            json={"text": "Show unit economics.", "investor_id": "fin_skeptic"},
        )
        assert synth.status_code == 200
        assert synth.json()["used_voice_provider"] is False
        assert synth.json()["text_fallback"] == "Show unit economics."

        stt = client.post(
            f"/api/sessions/{sid}/voice/transcribe",
            headers={"X-Session-Token": token},
            files={"file": ("clip.wav", b"RIFFDATA", "audio/wav")},
        )
        assert stt.status_code == 200
        assert stt.json()["used_voice_provider"] is False
