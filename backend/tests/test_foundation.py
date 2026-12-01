"""Stage 1 foundation tests: config security, health checks, DB failure honesty, audio validation."""

import io
import wave

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app.core.audio_validation import AudioValidationError, validate_audio_payload
from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app


def _make_valid_wav(duration_seconds: float = 0.5, sample_rate: int = 16000) -> bytes:
    """Generate a silent PCM WAV byte payload for validation tests."""
    buf = io.BytesIO()
    num_frames = int(duration_seconds * sample_rate)
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"\x00\x00" * num_frames)
    return buf.getvalue()


def test_production_requires_strong_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production", jwt_secret_key="", _env_file=None)

    with pytest.raises(ValidationError):
        Settings(app_env="production", jwt_secret_key="short-secret", _env_file=None)

    with pytest.raises(ValidationError):
        Settings(app_env="production", jwt_secret_key="changeme", _env_file=None)

    prod_settings = Settings(
        app_env="production",
        jwt_secret_key="a" * 40,
        _env_file=None,
    )
    assert prod_settings.allow_dev_verification_links is False
    assert prod_settings.using_ephemeral_dev_secret is False


def test_development_allows_ephemeral_secret_and_keyless_startup() -> None:
    dev_settings = Settings(app_env="development", jwt_secret_key="", _env_file=None)
    assert len(dev_settings.jwt_secret_key) >= 32
    assert dev_settings.using_ephemeral_dev_secret is True
    assert dev_settings.allow_dev_verification_links is True


def test_health_endpoint_keyless_sqlite(tmp_path) -> None:
    db_file = tmp_path / "test_stage1.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file}",
        _env_file=None,
    )
    app = create_app(settings_override=settings)
    with TestClient(app) as client:
        res = client.get("/api/v1/health")

    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["status"] == "healthy"
    assert body["database"]["dialect"] == "sqlite"
    assert body["database"]["status"] == "connected"
    assert body["demo_mode_enabled"] is True
    assert body["providers"]["stt"]["sarvam"] == "unconfigured"
    assert body["capabilities"]["multilingual_telugu_english"] == "unverified_pending_stage4_benchmark"
    assert body["capabilities"]["doubt_clustering"] == "provisional_unverified_pending_stage9"


def test_health_endpoint_reports_db_failure_honestly(tmp_path) -> None:
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{tmp_path / 'unused.db'}",
        _env_file=None,
    )
    app = create_app(settings_override=settings)

    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("Simulated DB connection failure")

    def broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db
    with TestClient(app) as client:
        res = client.get("/api/v1/health")

    assert res.status_code == 503
    body = res.json()
    assert body["ok"] is False
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "unreachable"


def test_audio_validation_accepts_valid_wav_and_rejects_malformed() -> None:
    valid_wav = _make_valid_wav(duration_seconds=0.5)
    info = validate_audio_payload(valid_wav, "audio/wav;codecs=pcm", max_size_mb=10, max_duration_seconds=120)
    assert info.detected_container == "wav"
    assert info.duration_seconds == pytest.approx(0.5, rel=0.05)

    with pytest.raises(AudioValidationError, match="empty"):
        validate_audio_payload(b"", "audio/wav")

    with pytest.raises(AudioValidationError, match="Unsupported audio MIME"):
        validate_audio_payload(valid_wav, "text/html")

    with pytest.raises(AudioValidationError, match="header signature"):
        validate_audio_payload(b"<html>not audio at all</html>", "audio/wav")

    with pytest.raises(AudioValidationError, match="exceeds maximum allowed size"):
        validate_audio_payload(valid_wav, "audio/wav", max_size_mb=0)

    long_wav = _make_valid_wav(duration_seconds=3.0)
    with pytest.raises(AudioValidationError, match="exceeds maximum of 2s"):
        validate_audio_payload(long_wav, "audio/wav", max_duration_seconds=2)


def test_spa_static_serving_and_api_precedence(tmp_path) -> None:
    db_file = tmp_path / "test_spa.db"
    static_dir = tmp_path / "static"
    assets_dir = static_dir / "assets"
    assets_dir.mkdir(parents=True)
    (static_dir / "index.html").write_text("<!doctype html><html><body><div id='root'></div></body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('helperai');", encoding="utf-8")

    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file}",
        _env_file=None,
    )
    app = create_app(settings_override=settings, static_dir_override=str(static_dir))
    with TestClient(app) as client:
        root_res = client.get("/")
        assert root_res.status_code == 200
        assert "text/html" in root_res.headers["content-type"]
        assert "<div id='root'></div>" in root_res.text

        student_res = client.get("/student")
        assert student_res.status_code == 200
        assert "<div id='root'></div>" in student_res.text

        teacher_res = client.get("/teacher")
        assert teacher_res.status_code == 200
        assert "<div id='root'></div>" in teacher_res.text

        asset_res = client.get("/assets/app.js")
        assert asset_res.status_code == 200
        assert "console.log('helperai');" in asset_res.text

        health_res = client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json()["status"] == "healthy"

        api_health_res = client.get("/api/v1/health")
        assert api_health_res.status_code == 200
        assert api_health_res.json()["ok"] is True

        missing_api_res = client.get("/api/v1/nonexistent")
        assert missing_api_res.status_code == 404
