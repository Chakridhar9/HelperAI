"""Sarvam AI Speech-to-Text adapter (provisional until Stage 4 empirical benchmark)."""

import time
from typing import Any

import httpx

from app.services.stt.base import (
    STTMalformedResponseError,
    STTProvider,
    STTProviderUnavailableError,
    STTResult,
)

_SARVAM_STT_URL = "https://api.sarvam.ai/speech-to-text"

_LANGUAGE_MAP = {
    "auto": "unknown",
    "unknown": "unknown",
    "en": "en-IN",
    "en-in": "en-IN",
    "en-us": "en-IN",
    "te": "te-IN",
    "te-in": "te-IN",
    "hi": "hi-IN",
    "hi-in": "hi-IN",
}


class SarvamSTTProvider(STTProvider):
    """Adapter for Sarvam AI speech-to-text REST API."""

    name = "sarvam"

    def __init__(
        self,
        api_key: str,
        model: str = "saarika:v2",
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
                "Sarvam API key is not configured.",
                provider=self.name,
                retryable=False,
            )

        sarvam_lang = _LANGUAGE_MAP.get((language_hint or "auto").lower(), "unknown")
        started = time.perf_counter()

        headers = {"api-subscription-key": self.api_key}
        files = {"file": (filename, audio_bytes, mime_type)}
        data = {"model": self.model, "language_code": sarvam_lang}

        try:
            if self._client_factory is not None:
                async with self._client_factory() as client:
                    resp = await client.post(
                        _SARVAM_STT_URL,
                        headers=headers,
                        files=files,
                        data=data,
                        timeout=self.timeout_seconds,
                    )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(
                        _SARVAM_STT_URL,
                        headers=headers,
                        files=files,
                        data=data,
                    )
        except httpx.TimeoutException as exc:
            raise STTProviderUnavailableError(
                "Sarvam STT request timed out.",
                provider=self.name,
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise STTProviderUnavailableError(
                f"Sarvam STT network error: {exc.__class__.__name__}",
                provider=self.name,
                retryable=True,
            ) from exc

        latency_ms = int((time.perf_counter() - started) * 1000)

        if resp.status_code in (401, 403):
            raise STTProviderUnavailableError(
                "Sarvam STT authentication failed (invalid API key).",
                provider=self.name,
                retryable=False,
            )
        if resp.status_code == 429 or resp.status_code >= 500:
            raise STTProviderUnavailableError(
                f"Sarvam STT temporarily unavailable (HTTP {resp.status_code}).",
                provider=self.name,
                retryable=True,
            )
        if resp.status_code >= 400:
            raise STTProviderUnavailableError(
                f"Sarvam STT rejected audio (HTTP {resp.status_code}).",
                provider=self.name,
                retryable=False,
            )

        try:
            payload = resp.json()
        except Exception as exc:
            raise STTMalformedResponseError(
                "Sarvam STT returned non-JSON response.",
                provider=self.name,
                retryable=False,
            ) from exc

        if not isinstance(payload, dict) or "transcript" not in payload:
            raise STTMalformedResponseError(
                "Sarvam STT response missing 'transcript' field.",
                provider=self.name,
                retryable=False,
            )

        transcript = payload.get("transcript")
        if not isinstance(transcript, str):
            raise STTMalformedResponseError(
                "Sarvam STT 'transcript' field is not a string.",
                provider=self.name,
                retryable=False,
            )

        detected_lang = payload.get("language_code") or sarvam_lang
        if not isinstance(detected_lang, str):
            detected_lang = "unknown"

        confidence_raw = payload.get("confidence")
        confidence: float | None = None
        if isinstance(confidence_raw, (int, float)):
            confidence = max(0.0, min(1.0, float(confidence_raw)))

        warnings: list[str] = []
        if not transcript.strip():
            warnings.append("Empty transcript returned by Sarvam STT.")

        return STTResult(
            transcript=transcript.strip(),
            detected_language=detected_lang,
            confidence=confidence,
            provider=self.name,
            latency_ms=latency_ms,
            warnings=warnings,
        )
