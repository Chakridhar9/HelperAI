"""FastAPI application factory for HelperAI."""

from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.db.base import Base
from app.db.session import get_engine
import app.models  # noqa: F401  Ensure ORM models are registered on Base.metadata


def _resolve_static_dir(static_dir_override: str | None = None) -> str | None:
    """Locate built frontend static assets if bundled in the container."""
    if static_dir_override:
        return static_dir_override if os.path.isdir(static_dir_override) else None
    static_candidates = [
        os.path.join(os.path.dirname(__file__), "..", "..", "static"),
        os.path.join(os.path.dirname(__file__), "..", "static"),
        "/app/static",
    ]
    return next((os.path.abspath(d) for d in static_candidates if os.path.isdir(d)), None)


def create_app(
    settings_override: Settings | None = None,
    static_dir_override: str | None = None,
) -> FastAPI:
    """Create and configure the HelperAI FastAPI modular monolith."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)
    logger = logging.getLogger("helperai.startup")
    static_dir = _resolve_static_dir(static_dir_override)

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
            "HelperAI started (env=%s, db=%s, demo_mode=%s, static_dir=%s)",
            settings.app_env,
            settings.database_dialect,
            settings.demo_mode_enabled,
            static_dir or "none",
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
        allow_origin_regex=r"^https?://.*\.up\.railway\.app$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_v1_router)

    # Health check alias at root level
    @app.get("/health", tags=["Health"], include_in_schema=False)
    def root_health():
        return {"status": "healthy", "service": settings.app_name}

    # Mount built frontend static files if present (unified production deployment)
    if static_dir:
        static_root = os.path.realpath(static_dir)
        assets_dir = os.path.join(static_root, "assets")
        if os.path.isdir(assets_dir):
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        index_file = os.path.join(static_root, "index.html")

        @app.get("/", include_in_schema=False)
        async def serve_root():
            if os.path.isfile(index_file):
                return FileResponse(index_file)
            raise HTTPException(status_code=404, detail="Frontend index.html not found")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = os.path.realpath(os.path.join(static_root, full_path))
            if candidate.startswith(static_root + os.sep) and os.path.isfile(candidate):
                return FileResponse(candidate)
            if os.path.isfile(index_file):
                return FileResponse(index_file)
            raise HTTPException(status_code=404, detail="Not Found")
    else:
        @app.get("/", tags=["Root"], include_in_schema=False)
        def root_info():
            return {
                "name": settings.app_name,
                "version": settings.app_version,
                "status": "online",
                "health": "/api/v1/health",
            }

    return app


app = create_app()
