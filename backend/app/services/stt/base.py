"""Speech-to-Text provider abstraction, result types, and structured errors."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class STTError(Exception):
    """Base error for speech-to-text failures."""

    def __init__(self, message: str, provider: str = "unknown", retryable: bool = False) -> None:
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable


class STTUnconfiguredError(STTError):
    """Raised when no STT provider API keys are configured."""


class STTProviderUnavailableError(STTError):
    """Raised when an STT provider times out, returns 5xx/429, or is unreachable."""


class STTMalformedResponseError(STTError):
    """Raised when an STT provider returns invalid JSON or missing expected fields."""


@dataclass(frozen=True)
class STTResult:
    """Normalized transcription output from an STT provider."""

    transcript: str
    detected_language: str
    confidence: float | None
    provider: str
    latency_ms: int
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class STTAttempt:
    """Audit record of a single provider attempt in the fallback chain."""

    provider: str
    success: bool
    latency_ms: int
    error: str | None = None


class STTProvider(ABC):
    """Abstract base class for Speech-to-Text provider adapters."""

    name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if the provider has a valid-looking API key configured."""

    @abstractmethod
    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        language_hint: str = "auto",
    ) -> STTResult:
        """Transcribe raw audio bytes in memory and return a normalized STTResult."""
