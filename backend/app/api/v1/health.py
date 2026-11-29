"""Health and runtime capability status endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import check_database_connection, get_db

router = APIRouter()


class HealthResponse(BaseModel):
    """Structured health check response — reports honest runtime and provider states."""

    ok: bool
    status: str
    app_name: str
    version: str
    environment: str
    timestamp: datetime
    database: dict[str, str]
    demo_mode_enabled: bool
    dev_shortcuts_allowed: bool
    providers: dict[str, dict[str, str]]
    capabilities: dict[str, str]
    privacy_notice: str


@router.get("/health", response_model=HealthResponse)
def health_check(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Verify database connectivity and report honest provider/capability status."""
    db_ok = check_database_connection(db)
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    provider_status = settings.get_provider_status()
    any_stt = any(v == "configured" for v in provider_status["stt"].values())
    any_llm = any(v == "configured" for v in provider_status["llm"].values())

    return HealthResponse(
        ok=db_ok,
        status="healthy" if db_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc),
        database={
            "dialect": settings.database_dialect,
            "status": "connected" if db_ok else "unreachable",
        },
        demo_mode_enabled=settings.demo_mode_enabled,
        dev_shortcuts_allowed=settings.allow_dev_verification_links,
        providers=provider_status,
        capabilities={
            "voice_stt": (
                "configured_pending_benchmark" if any_stt else "unconfigured_text_fallback_ready"
            ),
            "ai_structuring": (
                "configured_pending_benchmark" if any_llm else "unconfigured_deterministic_fallback"
            ),
            "multilingual_telugu_english": "unverified_pending_stage4_benchmark",
            "doubt_clustering": "provisional_unverified_pending_stage9",
            "websockets_auth": "enforced_classroom_ws_ready",
        },
        privacy_notice=(
            "Audio uploads are processed transiently and deleted immediately after transcription. "
            "When external AI or STT APIs are enabled, only required speech/question text is sent—"
            "never student names, emails, or account credentials."
        ),
    )
