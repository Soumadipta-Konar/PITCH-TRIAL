"""Tests for Stage 08 GnaniVoiceAdapter, CreditGuard blocks, and text fallbacks."""

from __future__ import annotations

import httpx

from pitchtrial.llm.guard import CreditGuard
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
        if request.url.path.endswith("/stt/transcribe"):
            return httpx.Response(200, json={"transcript": "We have 14 clinic pilots."})
        payload = request.read().decode("utf-8")
        seen_voices.append(payload)
        return httpx.Response(200, content=b"ID3FAKEAUDIO", headers={"content-type": "audio/mpeg"})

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
    assert tts_fin.used_voice_provider and tts_fin.audio_bytes == b"ID3FAKEAUDIO"
    assert tts_tech.used_voice_provider and tts_tech.audio_bytes == b"ID3FAKEAUDIO"
    assert SYNTHETIC_INVESTOR_VOICES["fin_skeptic"]["voice_id"] in seen_voices[0]
    assert SYNTHETIC_INVESTOR_VOICES["tech_skeptic"]["voice_id"] in seen_voices[1]
