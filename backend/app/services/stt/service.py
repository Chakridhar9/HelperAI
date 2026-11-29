"""STT provider orchestration, retry handling, and fallback chain."""

import asyncio
from dataclasses import dataclass
import logging
import time

from app.core.config import Settings
from app.services.stt.base import (
    STTAttempt,
    STTError,
    STTProvider,
    STTProviderUnavailableError,
    STTResult,
    STTUnconfiguredError,
)
from app.services.stt.groq_whisper import GroqWhisperSTTProvider
from app.services.stt.sarvam import SarvamSTTProvider

logger = logging.getLogger("helperai.stt")

LOW_CONFIDENCE_THRESHOLD = 0.65


@dataclass(frozen=True)
class STTServiceResponse:
    """Full transcription outcome including fallback audit and confidence flags."""

    result: STTResult
    attempts: list[STTAttempt]
    fallback_used: bool
    low_confidence: bool
    confidence_warning: str | None


class STTService:
    """Coordinates configured STT providers with retries and automatic fallback."""

    def __init__(
        self,
        providers: list[STTProvider],
        max_retries_per_provider: int = 1,
        retry_backoff_seconds: float = 0.25,
    ) -> None:
        self.providers = providers
        self.max_retries_per_provider = max_retries_per_provider
        self.retry_backoff_seconds = retry_backoff_seconds

    @classmethod
    def from_settings(cls, settings: Settings) -> "STTService":
        """Build the default STT fallback chain from runtime Settings."""
        providers: list[STTProvider] = [
            SarvamSTTProvider(api_key=settings.sarvam_api_key),
            GroqWhisperSTTProvider(api_key=settings.groq_api_key),
        ]
        return cls(providers=providers)

    def configured_providers(self) -> list[STTProvider]:
        """Return only providers that currently have credentials configured."""
        return [p for p in self.providers if p.is_configured()]

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        language_hint: str = "auto",
    ) -> STTServiceResponse:
        """Transcribe audio using configured providers in fallback order."""
        active = self.configured_providers()
        if not active:
            raise STTUnconfiguredError(
                "No Speech-to-Text provider API key is configured (SARVAM_API_KEY or GROQ_API_KEY). "
                "Please use the text fallback or configure a provider key.",
                provider="none",
                retryable=False,
            )

        attempts: list[STTAttempt] = []
        last_error: STTError | None = None

        for idx, provider in enumerate(active):
            max_tries = 1 + self.max_retries_per_provider
            for attempt_num in range(1, max_tries + 1):
                started = time.perf_counter()
                try:
                    result = await provider.transcribe(
                        audio_bytes=audio_bytes,
                        filename=filename,
                        mime_type=mime_type,
                        language_hint=language_hint,
                    )
                    attempts.append(
                        STTAttempt(
                            provider=provider.name,
                            success=True,
                            latency_ms=result.latency_ms,
                        )
                    )
                    low_conf, conf_warn = _evaluate_confidence(result)
                    return STTServiceResponse(
                        result=result,
                        attempts=attempts,
                        fallback_used=idx > 0,
                        low_confidence=low_conf,
                        confidence_warning=conf_warn,
                    )
                except STTError as exc:
                    elapsed_ms = int((time.perf_counter() - started) * 1000)
                    last_error = exc
                    attempts.append(
                        STTAttempt(
                            provider=provider.name,
                            success=False,
                            latency_ms=elapsed_ms,
                            error=str(exc),
                        )
                    )
                    logger.warning(
                        "STT provider '%s' failed (attempt %d/%d, retryable=%s): %s",
                        provider.name,
                        attempt_num,
                        max_tries,
                        exc.retryable,
                        exc,
                    )
                    if exc.retryable and attempt_num < max_tries:
                        await asyncio.sleep(self.retry_backoff_seconds * attempt_num)
                        continue
                    break

        raise STTProviderUnavailableError(
            f"All configured STT providers failed. Last error: {last_error}",
            provider=last_error.provider if last_error else "unknown",
            retryable=False,
        )


def _evaluate_confidence(result: STTResult) -> tuple[bool, str | None]:
    """Flag empty transcripts, provider warnings, or low confidence scores."""
    if not result.transcript.strip():
        return (
            True,
            "No clear speech was detected in the recording. Please review, re-record, or type your doubt.",
        )
    if result.confidence is not None and result.confidence < LOW_CONFIDENCE_THRESHOLD:
        return (
            True,
            f"Transcription confidence is low ({round(result.confidence * 100)}%). Please review and edit carefully before continuing.",
        )
    if result.warnings:
        return (
            True,
            f"{result.warnings[0]} Please review and edit your transcript if needed.",
        )
    return False, None
