"""Live smoke verification for Gnani.ai Vachana TTS + STT (HA-006)."""

from __future__ import annotations

import pytest

from pitchtrial.config import Settings
from pitchtrial.llm.guard import CreditGuard
from pitchtrial.voice import GnaniVoiceAdapter


@pytest.mark.live
def test_live_gnani_tts_and_stt_round_trip() -> None:
    settings = Settings()
    if (
        settings.pitchtrial_offline_mode
        or not settings.enable_voice_gnani
        or not settings.gnani_api_key.get_secret_value()
        or settings.budget_gnani <= 0
    ):
        pytest.skip("Gnani live voice test requires key, ENABLE_VOICE_GNANI=true, and budget > 0")

    guard = CreditGuard.from_settings(settings)
    adapter = GnaniVoiceAdapter.from_settings(settings, guard=guard)

    tts = adapter.synthesize("Monthly revenue is five lakh.", investor_id="fin_skeptic")
    assert tts.used_voice_provider, tts.fallback_reason
    assert tts.audio_bytes is not None and len(tts.audio_bytes) > 1000

    stt = adapter.transcribe(tts.audio_bytes, language="en-IN")
    assert stt.used_voice_provider, stt.fallback_reason
    assert "revenue" in stt.text.lower()
