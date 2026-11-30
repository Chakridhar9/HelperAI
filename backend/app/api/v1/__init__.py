"""API v1 router registry."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.classrooms import router as classrooms_router
from app.api.v1.doubt import router as doubt_router
from app.api.v1.doubts import router as doubts_router
from app.api.v1.health import router as health_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.voice import router as voice_router
from app.api.v1.ws import router as ws_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router, tags=["Health"])
api_v1_router.include_router(auth_router)
api_v1_router.include_router(classrooms_router)
api_v1_router.include_router(voice_router)
api_v1_router.include_router(doubt_router)
api_v1_router.include_router(doubts_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(ws_router)
