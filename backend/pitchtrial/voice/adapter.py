"""Feature-flagged Gnani.ai voice adapter with CreditGuard and automatic text fallback.

Voice is strictly optional; any disabled flag, budget block, permission denial, or
network error falls back seamlessly to the text arena without storing audio.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from pitchtrial.config import Settings
from pitchtrial.llm.guard import BudgetExceededError, CreditGuard

# Distinct synthetic non-cloning Timbre v3.0 voice presets per investor role.
SYNTHETIC_INVESTOR_VOICES: dict[str, dict[str, str]] = {
    "fin_skeptic": {"voice": "Shivani", "style": "measured"},
    "tech_skeptic": {"voice": "Devansh", "style": "dry"},
    "market_detective": {"voice": "Vasudha", "style": "direct"},
    "predatory_neg": {"voice": "Prakash", "style": "firm"},
}

SUPPORTED_AUDIO_CONTENT_TYPES = {
    "audio/wav",
    "audio/wave",
    "audio/x-wav",
    "audio/mpeg",
    "audio/webm",
}

MAX_AUDIO_BYTES = 2 * 1024 * 1024  # 2 MiB per turn clip


@dataclass(frozen=True)
class VoiceTranscriptionResult:
    text: str
    used_voice_provider: bool
    fallback_reason: str | None = None


@dataclass(frozen=True)
class VoiceSynthesisResult:
    audio_bytes: bytes | None
    mime_type: str | None
    text_fallback: str
    used_voice_provider: bool
    fallback_reason: str | None = None


class VoiceProvider(Protocol):
    def transcribe(
        self, audio_bytes: bytes, *, language: str = "en-IN"
    ) -> VoiceTranscriptionResult: ...

    def synthesize(
        self, text: str, *, investor_id: str, language: str = "en-IN"
    ) -> VoiceSynthesisResult: ...


class GnaniVoiceAdapter:
    """Gnani.ai Vachana STT/TTS adapter (Prisma v3.0 + Timbre v3.0)."""

    def __init__(
        self,
        *,
        enabled: bool,
        api_key: str,
        guard: CreditGuard,
        stt_url: str = "https://api.vachana.ai/stt/v3",
        tts_url: str = "https://api.vachana.ai/api/v1/tts/inference",
        timeout_seconds: float = 20.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.enabled = enabled
        self._api_key = api_key
        self.guard = guard
        self.stt_url = stt_url
        self.tts_url = tts_url
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        guard: CreditGuard | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> GnaniVoiceAdapter:
        return cls(
            enabled=settings.enable_voice_gnani,
            api_key=settings.gnani_api_key.get_secret_value(),
            guard=guard or CreditGuard.from_settings(settings),
            stt_url=settings.gnani_stt_url,
            tts_url=settings.gnani_tts_url,
            transport=transport,
        )

    def transcribe(
        self,
        audio_bytes: bytes,
        *,
        language: str = "en-IN",
        text_alternative: str = "",
    ) -> VoiceTranscriptionResult:
        if not self.enabled:
            return VoiceTranscriptionResult(
                text=text_alternative,
                used_voice_provider=False,
                fallback_reason="ENABLE_VOICE_GNANI=false",
            )
        if not self._api_key:
            return VoiceTranscriptionResult(
                text=text_alternative,
                used_voice_provider=False,
                fallback_reason="Missing GNANI_API_KEY (HA-006)",
            )
        if not audio_bytes or len(audio_bytes) > MAX_AUDIO_BYTES:
            return VoiceTranscriptionResult(
                text=text_alternative,
                used_voice_provider=False,
                fallback_reason="Audio clip empty or exceeds 2 MiB limit",
            )

        estimated_units = max(10, len(audio_bytes) // 1024)
        try:
            self.guard.check_or_raise("gnani", estimated_units, "gnani_stt")
        except BudgetExceededError as exc:
            return VoiceTranscriptionResult(
                text=text_alternative,
                used_voice_provider=False,
                fallback_reason=str(exc),
            )

        try:
            with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
                resp = client.post(
                    self.stt_url,
                    headers={"X-API-Key-ID": self._api_key},
                    files={"audio_file": ("clip.wav", audio_bytes, "audio/wav")},
                    data={"model": "prisma-v3.0", "language_code": language},
                )
            if resp.status_code >= 400:
                return VoiceTranscriptionResult(
                    text=text_alternative,
                    used_voice_provider=False,
                    fallback_reason=f"Gnani STT HTTP {resp.status_code}",
                )
            transcript = str(resp.json().get("transcript", "")).strip()
            self.guard.record("gnani", "gnani_stt", estimated_units, estimated_units)
            return VoiceTranscriptionResult(
                text=transcript or text_alternative,
                used_voice_provider=bool(transcript),
            )
        except (httpx.HTTPError, ValueError):
            return VoiceTranscriptionResult(
                text=text_alternative,
                used_voice_provider=False,
                fallback_reason="Gnani STT transport/parse error; fell back to text.",
            )

    def synthesize(
        self,
        text: str,
        *,
        investor_id: str,
        language: str = "en-IN",
    ) -> VoiceSynthesisResult:
        if not self.enabled or not self._api_key:
            return VoiceSynthesisResult(
                audio_bytes=None,
                mime_type=None,
                text_fallback=text,
                used_voice_provider=False,
                fallback_reason="Voice synthesis disabled or credentials missing (HA-006).",
            )

        estimated_units = max(1, len(text))
        try:
            self.guard.check_or_raise("gnani", estimated_units, "gnani_tts")
        except BudgetExceededError as exc:
            return VoiceSynthesisResult(
                audio_bytes=None,
                mime_type=None,
                text_fallback=text,
                used_voice_provider=False,
                fallback_reason=str(exc),
            )

        voice_cfg = SYNTHETIC_INVESTOR_VOICES.get(
            investor_id, SYNTHETIC_INVESTOR_VOICES["fin_skeptic"]
        )
        try:
            with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
                resp = client.post(
                    self.tts_url,
                    headers={
                        "X-API-Key-ID": self._api_key,
                        "Content-Type": "application/json",
                    },
                    json={
                        "text": text[:1500],
                        "voice": voice_cfg["voice"],
                        "model": "timbre-v3.0",
                        "language": language,
                        "audio_config": {"sample_rate": 16000, "container": "wav"},
                    },
                )
            if resp.status_code >= 400 or not resp.content:
                return VoiceSynthesisResult(
                    audio_bytes=None,
                    mime_type=None,
                    text_fallback=text,
                    used_voice_provider=False,
                    fallback_reason=f"Gnani TTS HTTP {resp.status_code}",
                )
            self.guard.record("gnani", "gnani_tts", estimated_units, estimated_units)
            return VoiceSynthesisResult(
                audio_bytes=resp.content,
                mime_type=resp.headers.get("content-type", "audio/wav"),
                text_fallback=text,
                used_voice_provider=True,
            )
        except httpx.HTTPError:
            return VoiceSynthesisResult(
                audio_bytes=None,
                mime_type=None,
                text_fallback=text,
                used_voice_provider=False,
                fallback_reason="Gnani TTS transport error; fell back to text.",
            )
