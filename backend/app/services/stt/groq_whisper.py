"""Groq Whisper Speech-to-Text adapter (provisional until Stage 4 empirical benchmark)."""

import math
import time
from typing import Any

import httpx

from app.services.stt.base import (
    STTMalformedResponseError,
    STTProvider,
    STTProviderUnavailableError,
    STTResult,
)

_GROQ_TRANSCRIBE_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

_LANGUAGE_MAP = {
    "auto": None,
    "unknown": None,
    "en": "en",
    "en-in": "en",
    "en-us": "en",
    "te": "te",
    "te-in": "te",
    "hi": "hi",
    "hi-in": "hi",
}


class GroqWhisperSTTProvider(STTProvider):
    """Adapter for Groq OpenAI-compatible Whisper transcription endpoint."""

    name = "groq"

    def __init__(
        self,
        api_key: str,
        model: str = "whisper-large-v3-turbo",
        timeout_seconds: float = 25.0,
        client_factory: Any = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._client_factory = client_factory

    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        language_hint: str = "auto",
    ) -> STTResult:
        if not self.is_configured():
            raise STTProviderUnavailableError(
                "Groq API key is not configured.",
                provider=self.name,
                retryable=False,
            )

        groq_lang = _LANGUAGE_MAP.get((language_hint or "auto").lower())
        started = time.perf_counter()

        headers = {"Authorization": f"Bearer {self.api_key}"}
        files = {"file": (filename, audio_bytes, mime_type)}
        data: dict[str, str] = {
            "model": self.model,
            "response_format": "verbose_json",
        }
        if groq_lang:
            data["language"] = groq_lang

        try:
            if self._client_factory is not None:
                async with self._client_factory() as client:
                    resp = await client.post(
                        _GROQ_TRANSCRIBE_URL,
                        headers=headers,
                        files=files,
                        data=data,
                        timeout=self.timeout_seconds,
                    )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(
                        _GROQ_TRANSCRIBE_URL,
                        headers=headers,
                        files=files,
                        data=data,
                    )
        except httpx.TimeoutException as exc:
            raise STTProviderUnavailableError(
                "Groq Whisper request timed out.",
                provider=self.name,
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise STTProviderUnavailableError(
                f"Groq Whisper network error: {exc.__class__.__name__}",
                provider=self.name,
                retryable=True,
            ) from exc

        latency_ms = int((time.perf_counter() - started) * 1000)

        if resp.status_code in (401, 403):
            raise STTProviderUnavailableError(
                "Groq Whisper authentication failed (invalid API key).",
                provider=self.name,
                retryable=False,
            )
        if resp.status_code == 429 or resp.status_code >= 500:
            raise STTProviderUnavailableError(
                f"Groq Whisper temporarily unavailable (HTTP {resp.status_code}).",
                provider=self.name,
                retryable=True,
            )
        if resp.status_code >= 400:
            raise STTProviderUnavailableError(
                f"Groq Whisper rejected audio (HTTP {resp.status_code}).",
                provider=self.name,
                retryable=False,
            )

        try:
            payload = resp.json()
        except Exception as exc:
            raise STTMalformedResponseError(
                "Groq Whisper returned non-JSON response.",
                provider=self.name,
                retryable=False,
            ) from exc

        if not isinstance(payload, dict) or "text" not in payload:
            raise STTMalformedResponseError(
                "Groq Whisper response missing 'text' field.",
                provider=self.name,
                retryable=False,
            )

        text = payload.get("text")
        if not isinstance(text, str):
            raise STTMalformedResponseError(
                "Groq Whisper 'text' field is not a string.",
                provider=self.name,
                retryable=False,
            )

        detected_lang = payload.get("language") or groq_lang or "unknown"
        if not isinstance(detected_lang, str):
            detected_lang = "unknown"

        confidence, warnings = _estimate_whisper_confidence(payload)
        if not text.strip():
            warnings.append("Empty transcript returned by Groq Whisper.")

        return STTResult(
            transcript=text.strip(),
            detected_language=detected_lang,
            confidence=confidence,
            provider=self.name,
            latency_ms=latency_ms,
            warnings=warnings,
        )


def _estimate_whisper_confidence(payload: dict[str, Any]) -> tuple[float | None, list[str]]:
    """Derive an approximate 0..1 confidence score from Whisper segment logprobs."""
    segments = payload.get("segments")
    if not isinstance(segments, list) or not segments:
        return None, []

    probs: list[float] = []
    no_speech_probs: list[float] = []
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        avg_logprob = seg.get("avg_logprob")
        if isinstance(avg_logprob, (int, float)):
            # Whisper avg_logprob is <= 0; exp(avg_logprob) maps smoothly into (0, 1]
            probs.append(max(0.0, min(1.0, math.exp(float(avg_logprob)))))
        nsp = seg.get("no_speech_prob")
        if isinstance(nsp, (int, float)):
            no_speech_probs.append(float(nsp))

    warnings: list[str] = []
    if no_speech_probs and (sum(no_speech_probs) / len(no_speech_probs)) > 0.65:
        warnings.append("High no-speech probability detected in audio.")

    if not probs:
        return None, warnings
    avg_conf = sum(probs) / len(probs)
    return round(avg_conf, 3), warnings
