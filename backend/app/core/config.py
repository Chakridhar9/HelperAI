"""Application configuration with strict production secret & auth isolation."""

from functools import lru_cache
import secrets
from typing import Literal

from pydantic import Field, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_MARKERS = {
    "changeme",
    "secret",
    "dev-secret",
    "your-secret-key",
    "replace-me",
    "helperai-dev-secret",
}


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = Field(default="development")
    app_name: str = Field(default="HelperAI")
    app_version: str = Field(default="0.1.0")
    app_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = Field(default="INFO")

    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    # Security
    jwt_secret_key: str = Field(default="")
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=60, ge=5, le=1440)
    using_ephemeral_dev_secret: bool = Field(default=False, exclude=True)

    # Database (SQLite default locally; PostgreSQL URL supported for Docker/deployment)
    database_url: str = Field(default="sqlite:///./helperai.db")

    # Demo mode
    demo_mode_enabled: bool = Field(default=True)

    # Optional Speech-to-Text providers (Stage 4 benchmark candidates — provisional)
    sarvam_api_key: str = Field(default="")
    groq_api_key: str = Field(default="")
    deepgram_api_key: str = Field(default="")
    openai_api_key: str = Field(default="")

    # Optional LLM providers (Stage 5 benchmark candidates — provisional)
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-1.5-flash")
    groq_model: str = Field(default="llama-3.3-70b-versatile")
    doubt_ai_provider: str = Field(default="auto")

    # Optional Email (SMTP)
    smtp_host: str = Field(default="")
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str = Field(default="")
    smtp_password: str = Field(default="")
    smtp_from: str = Field(default="noreply@helperai.local")
    smtp_use_tls: bool = Field(default=True)

    # Audio guardrails
    max_audio_size_mb: int = Field(default=10, ge=1, le=50)
    max_audio_duration_seconds: int = Field(default=120, ge=5, le=600)

    @model_validator(mode="after")
    def validate_security_boundaries(self) -> "Settings":
        """Enforce production JWT secret requirements and isolate dev secrets."""
        raw_secret = (self.jwt_secret_key or "").strip()

        # Normalize PostgreSQL URL scheme for SQLAlchemy (handles postgres:// and postgresql://)
        db_url = (self.database_url or "").strip()
        if db_url.startswith("postgres://"):
            # Railway and Heroku default to postgres://
            # Map to postgresql+psycopg:// (or postgresql+psycopg2://)
            self.database_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
        elif db_url.startswith("postgresql://") and not db_url.startswith("postgresql+"):
            # If standard postgresql:// without explicit driver, use postgresql+psycopg://
            self.database_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)

        if self.app_env == "production":
            if not raw_secret or len(raw_secret) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be explicitly set and at least 32 characters in production."
                )
            if raw_secret.lower() in _INSECURE_SECRET_MARKERS:
                raise ValueError("JWT_SECRET_KEY cannot use a placeholder or insecure default in production.")
            self.jwt_secret_key = raw_secret
            self.using_ephemeral_dev_secret = False
        else:
            if not raw_secret:
                self.jwt_secret_key = secrets.token_urlsafe(32)
                self.using_ephemeral_dev_secret = True
            else:
                self.jwt_secret_key = raw_secret
                self.using_ephemeral_dev_secret = False

        return self

    @computed_field
    @property
    def allow_dev_verification_links(self) -> bool:
        """Dev verification shortcuts are strictly impossible in production."""
        return self.app_env in {"development", "test"}

    @computed_field
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @computed_field
    @property
    def database_dialect(self) -> str:
        """Return safe database dialect name without exposing credentials."""
        if self.database_url.startswith("sqlite"):
            return "sqlite"
        if self.database_url.startswith("postgresql"):
            return "postgresql"
        return "other"

    def get_provider_status(self) -> dict[str, dict[str, str]]:
        """Report configured vs unconfigured external providers without leaking keys."""
        return {
            "stt": {
                "sarvam": "configured" if bool(self.sarvam_api_key.strip()) else "unconfigured",
                "groq": "configured" if bool(self.groq_api_key.strip()) else "unconfigured",
                "deepgram": "configured" if bool(self.deepgram_api_key.strip()) else "unconfigured",
                "openai": "configured" if bool(self.openai_api_key.strip()) else "unconfigured",
            },
            "llm": {
                "gemini": "configured" if bool(self.gemini_api_key.strip()) else "unconfigured",
                "groq": "configured" if bool(self.groq_api_key.strip()) else "unconfigured",
                "openai": "configured" if bool(self.openai_api_key.strip()) else "unconfigured",
            },
            "email": {
                "smtp": "configured" if bool(self.smtp_host.strip()) else "unconfigured",
            },
        }


@lru_cache
def get_settings() -> Settings:
    """Cached settings loader for dependency injection."""
    return Settings()
