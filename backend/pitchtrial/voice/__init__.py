"""Optional voice integration package (feature-flagged off by default)."""

from pitchtrial.voice.adapter import (
    SYNTHETIC_INVESTOR_VOICES,
    GnaniVoiceAdapter,
    VoiceProvider,
    VoiceSynthesisResult,
    VoiceTranscriptionResult,
)

__all__ = [
    "GnaniVoiceAdapter",
    "SYNTHETIC_INVESTOR_VOICES",
    "VoiceProvider",
    "VoiceSynthesisResult",
    "VoiceTranscriptionResult",
]
