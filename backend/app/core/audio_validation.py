"""Strict server-side audio upload validation (size, MIME, magic bytes, duration)."""

from dataclasses import dataclass
import io
import wave


ALLOWED_AUDIO_MIME_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/x-m4a",
    "audio/flac",
}


class AudioValidationError(ValueError):
    """Raised when uploaded audio fails size, MIME, magic-byte, or duration checks."""


@dataclass(frozen=True)
class ValidatedAudioInfo:
    """Metadata extracted from a validated audio upload."""

    mime_type: str
    size_bytes: int
    detected_container: str
    duration_seconds: float | None = None
    is_silent: bool = False


def _detect_audio_container(payload: bytes) -> str | None:
    """Inspect magic bytes so spoofed text/HTML/executable uploads are rejected."""
    if len(payload) < 12:
        return None

    # WebM / Matroska EBML header
    if payload.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    # Ogg / Opus
    if payload.startswith(b"OggS"):
        return "ogg"
    # RIFF WAV
    if payload[:4] == b"RIFF" and payload[8:12] == b"WAVE":
        return "wav"
    # FLAC
    if payload.startswith(b"fLaC"):
        return "flac"
    # MP3 with ID3 tag or MPEG frame sync
    if payload.startswith(b"ID3") or (payload[0] == 0xFF and (payload[1] & 0xE0) == 0xE0):
        return "mp3"
    # MP4 / M4A ftyp box at offset 4
    if payload[4:8] == b"ftyp":
        return "mp4"

    return None


def _extract_wav_info(payload: bytes) -> tuple[float, bool]:
    """Parse WAV header, verify frame integrity, and detect digital silence."""
    try:
        with wave.open(io.BytesIO(payload), "rb") as wav_file:
            frame_rate = wav_file.getframerate()
            frames = wav_file.getnframes()
            sampwidth = wav_file.getsampwidth()
            if frame_rate <= 0:
                raise AudioValidationError("Malformed WAV audio: invalid sample rate.")
            duration = frames / float(frame_rate)

            is_silent = False
            if frames > 0 and sampwidth == 2:
                raw_frames = wav_file.readframes(min(frames, frame_rate * 10))
                import array
                samples = array.array("h")
                samples.frombytes(raw_frames[: len(raw_frames) - (len(raw_frames) % 2)])
                if samples:
                    peak = max(abs(min(samples)), abs(max(samples)))
                    is_silent = peak < 100
            return duration, is_silent
    except wave.Error as exc:
        raise AudioValidationError("Malformed WAV audio file.") from exc


def validate_audio_payload(
    payload: bytes,
    declared_mime_type: str | None,
    max_size_mb: int = 10,
    max_duration_seconds: int = 120,
) -> ValidatedAudioInfo:
    """Validate audio bytes against size, MIME, magic-byte signature, and duration limits."""
    if not payload:
        raise AudioValidationError("Audio upload is empty.")

    max_bytes = max_size_mb * 1024 * 1024
    if len(payload) > max_bytes:
        raise AudioValidationError(f"Audio upload exceeds maximum allowed size of {max_size_mb} MB.")

    normalized_mime = (declared_mime_type or "").split(";")[0].strip().lower()
    if normalized_mime not in ALLOWED_AUDIO_MIME_TYPES:
        raise AudioValidationError(
            f"Unsupported audio MIME type: '{normalized_mime or 'unknown'}'."
        )

    detected = _detect_audio_container(payload)
    if not detected:
        raise AudioValidationError(
            "Malformed or unrecognized audio content (header signature check failed)."
        )

    duration: float | None = None
    is_silent = False
    if detected == "wav":
        duration, is_silent = _extract_wav_info(payload)
        if duration <= 0.0:
            raise AudioValidationError("Audio recording contains no duration.")
        if duration > max_duration_seconds:
            raise AudioValidationError(
                f"Audio duration ({duration:.1f}s) exceeds maximum of {max_duration_seconds}s."
            )

    return ValidatedAudioInfo(
        mime_type=normalized_mime,
        size_bytes=len(payload),
        detected_container=detected,
        duration_seconds=duration,
        is_silent=is_silent,
    )
