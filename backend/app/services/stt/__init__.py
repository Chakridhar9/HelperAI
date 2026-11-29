"""Speech-to-Text service package."""

from app.services.stt.base import (
    STTAttempt,
    STTError,
    STTMalformedResponseError,
    STTProvider,
    STTProviderUnavailableError,
    STTResult,
    STTUnconfiguredError,
)
from app.services.stt.groq_whisper import GroqWhisperSTTProvider
from app.services.stt.sarvam import SarvamSTTProvider
from app.services.stt.service import STTService, STTServiceResponse

__all__ = [
    "GroqWhisperSTTProvider",
    "STTAttempt",
    "STTError",
    "STTMalformedResponseError",
    "STTProvider",
    "STTProviderUnavailableError",
    "STTResult",
    "STTService",
    "STTServiceResponse",
    "STTUnconfiguredError",
    "SarvamSTTProvider",
]
