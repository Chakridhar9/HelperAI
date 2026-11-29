"""Voice/STT transcription endpoint — audio never stored, transcript returned immediately."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.core.audio_validation import AudioValidationError, validate_audio_payload
from app.core.config import Settings, get_settings
from app.core.security import get_current_user
from app.models.user import User
from app.services.stt import (
    STTAttempt,
    STTService,
    STTUnconfiguredError,
    STTProviderUnavailableError,
    STTMalformedResponseError,
)

logger = logging.getLogger("helperai.voice")

router = APIRouter(prefix="/voice", tags=["Voice"])


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class TranscriptionResponse(BaseModel):
    """Full transcription result returned to the student."""
    ok: bool
    transcript: str
    detected_language: str
    confidence: float | None
    low_confidence: bool
    confidence_warning: str | None
    provider: str
    latency_ms: int
    warnings: list[str]
    fallback_used: bool
    attempts: list[dict]
    # Privacy audit
    audio_retained: bool = False
    privacy_note: str = (
        "Audio was processed transiently in memory and not stored. "
        "Only the resulting transcript text is returned."
    )


class STTStatusResponse(BaseModel):
    """Honest runtime status of configured STT providers."""
    providers: dict[str, dict]
    any_configured: bool
    text_fallback_available: bool


# ---------------------------------------------------------------------------
# STT dependency
# ---------------------------------------------------------------------------

def get_stt_service(settings: Annotated[Settings, Depends(get_settings)]) -> STTService:
    return STTService.from_settings(settings)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    summary="Transcribe audio (never stored)",
)
async def transcribe_audio(
    user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    stt: Annotated[STTService, Depends(get_stt_service)],
    audio: Annotated[UploadFile, File(description="Audio recording (WebM, WAV, OGG, MP4)")],
    language_hint: Annotated[str, Form()] = "auto",
) -> TranscriptionResponse:
    """
    Accept a student audio upload, validate it strictly, transcribe via configured
    STT providers (with fallback), and return the transcript.

    The audio bytes are NEVER persisted — they are read into memory, processed,
    and immediately discarded. No audio file is written to disk.
    """
    # 1. Read into memory — explicit byte limit enforced by content_length guard
    max_bytes = settings.max_audio_size_mb * 1024 * 1024
    audio_bytes = await audio.read(max_bytes + 1)

    # 2. Validate (size, MIME, magic bytes, WAV duration)
    try:
        validated = validate_audio_payload(
            payload=audio_bytes,
            declared_mime_type=audio.content_type or "",
            max_size_mb=settings.max_audio_size_mb,
            max_duration_seconds=settings.max_audio_duration_seconds,
        )
    except AudioValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # 3. Detect digitally silent WAV (no-speech scenario)
    if validated.is_silent:
        logger.info(
            "Silent audio upload detected from user=%s (size=%d bytes, container=%s)",
            user.id,
            validated.size_bytes,
            validated.detected_container,
        )
        return TranscriptionResponse(
            ok=True,
            transcript="",
            detected_language="unknown",
            confidence=None,
            low_confidence=True,
            confidence_warning=(
                "No audible speech detected in the recording. "
                "Please re-record or switch to text input."
            ),
            provider="local_silence_detector",
            latency_ms=0,
            warnings=["Silent recording detected."],
            fallback_used=False,
            attempts=[],
        )

    # 4. Determine filename to pass to STT providers
    safe_filename = audio.filename or f"upload.{validated.detected_container}"

    # 5. Transcribe — log that no PII is sent beyond required audio/text
    logger.info(
        "Transcribing audio (user=%s, container=%s, size=%d bytes, lang=%s, providers=%s). "
        "Audio is processed transiently — not persisted.",
        user.id,
        validated.detected_container,
        validated.size_bytes,
        language_hint,
        [p.name for p in stt.configured_providers()],
    )

    try:
        svc_response = await stt.transcribe(
            audio_bytes=audio_bytes,
            filename=safe_filename,
            mime_type=validated.mime_type,
            language_hint=language_hint,
        )
    except STTUnconfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "No Speech-to-Text provider is configured. "
                "Please add SARVAM_API_KEY or GROQ_API_KEY to .env, "
                "or use the text fallback to type your doubt."
            ),
        ) from exc
    except STTProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"STT transcription failed: {exc}",
        ) from exc
    except STTMalformedResponseError as exc:
        logger.error("Malformed STT response from '%s': %s", exc.provider, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The speech recognition provider returned an unexpected response.",
        ) from exc

    return TranscriptionResponse(
        ok=True,
        transcript=svc_response.result.transcript,
        detected_language=svc_response.result.detected_language,
        confidence=svc_response.result.confidence,
        low_confidence=svc_response.low_confidence,
        confidence_warning=svc_response.confidence_warning,
        provider=svc_response.result.provider,
        latency_ms=svc_response.result.latency_ms,
        warnings=svc_response.result.warnings,
        fallback_used=svc_response.fallback_used,
        attempts=[
            {
                "provider": a.provider,
                "success": a.success,
                "latency_ms": a.latency_ms,
                "error": a.error,
            }
            for a in svc_response.attempts
        ],
    )


@router.get("/stt-status", response_model=STTStatusResponse)
def stt_status(
    _user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> STTStatusResponse:
    """Return the honest configuration status of each STT provider (no key values exposed)."""
    stt = STTService.from_settings(settings)
    provider_info: dict[str, dict] = {}
    for p in stt.providers:
        provider_info[p.name] = {
            "configured": p.is_configured(),
            "status": "ready" if p.is_configured() else "unconfigured — API key not set",
        }
    any_configured = bool(stt.configured_providers())
    return STTStatusResponse(
        providers=provider_info,
        any_configured=any_configured,
        text_fallback_available=True,
    )
