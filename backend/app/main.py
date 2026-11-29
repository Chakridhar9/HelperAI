"""FastAPI application factory for HelperAI."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.db.base import Base
from app.db.session import get_engine
import app.models  # noqa: F401  Ensure ORM models are registered on Base.metadata


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the HelperAI FastAPI modular monolith."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)
    logger = logging.getLogger("helperai.startup")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.app_env != "production" and settings.using_ephemeral_dev_secret:
            logger.warning(
                "Using ephemeral development JWT secret (not suitable for production)."
            )
        if settings.database_dialect == "sqlite":
            # Ensure local SQLite tables exist on clean start; Alembic handles explicit migrations.
            Base.metadata.create_all(bind=get_engine(settings.database_url))
        logger.info(
            "HelperAI started (env=%s, db=%s, demo_mode=%s)",
            settings.app_env,
            settings.database_dialect,
            settings.demo_mode_enabled,
        )
        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="HelperAI — Voice-first Classroom Doubt Assistant API",
        lifespan=lifespan,
    )

    if settings_override is not None:
        app.dependency_overrides[get_settings] = lambda: settings_override

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_v1_router)

    return app


app = create_app()
