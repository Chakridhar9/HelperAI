"""API router for AI doubt understanding, clarification, and teacher-ready structuring."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.security import get_current_user
from app.models.user import User
from app.services.doubt import (
    DoubtAnalysis,
    DoubtEngineService,
    TeacherReadyDoubt,
)

logger = logging.getLogger("helperai.doubt.api")

router = APIRouter(prefix="/doubt", tags=["Doubt Understanding"])


# ---------------------------------------------------------------------------
# Request & Response Schemas
# ---------------------------------------------------------------------------

class DoubtAnalysisRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000, description="Raw student doubt text or transcript")
    language_hint: str = Field(default="auto", description="Optional language hint (e.g. 'en', 'te', 'te-en')")
    context_history: list[dict[str, str]] | None = Field(default=None, description="Optional conversation turns")


class DoubtClarifyRequest(BaseModel):
    original_text: str = Field(..., min_length=1, max_length=5000, description="Original raw doubt")
    clarification_question: str = Field(..., min_length=1, description="Question asked to student")
    student_answer: str = Field(..., min_length=1, max_length=2000, description="Student's answer")
    previous_analysis: dict[str, Any] | None = Field(default=None, description="Previous doubt analysis dict")


class ConceptExplanationRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=300, description="Concept or topic to explain")
    context: str | None = Field(default=None, description="Optional context or student problem")
    language: str = Field(default="en", description="Preferred explanation language")


class TeacherReadyPreviewRequest(BaseModel):
    original_text: str = Field(..., min_length=1)
    structured_title: str = Field(..., min_length=1, max_length=300)
    structured_question: str = Field(..., min_length=1, max_length=5000)
    subject: str | None = None
    topic: str | None = None
    subtopic: str | None = None
    context_notes: str | None = None
    detected_language: str = "en"
    confirmed_by_student: bool = False
    is_anonymous: bool = False


class DoubtAnalysisResponse(BaseModel):
    ok: bool = True
    analysis: dict[str, Any]
    fallback_used: bool
    primary_provider: str
    attempts: list[dict[str, Any]]
    ai_enhanced: bool


class ConceptExplanationResponse(BaseModel):
    ok: bool = True
    explanation: dict[str, Any]
    fallback_used: bool
    attempts: list[dict[str, Any]]


class TeacherReadyPreviewResponse(BaseModel):
    ok: bool = True
    doubt: dict[str, Any]
    ready_for_submission: bool


class LLMStatusResponse(BaseModel):
    providers: dict[str, dict[str, Any]]
    any_external_configured: bool
    fallback_available: bool
    active_primary: str


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------

def get_doubt_service(settings: Annotated[Settings, Depends(get_settings)]) -> DoubtEngineService:
    return DoubtEngineService.from_settings(settings)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/analyze",
    response_model=DoubtAnalysisResponse,
    summary="Analyze student doubt and extract structured intent",
)
async def analyze_doubt(
    request: DoubtAnalysisRequest,
    user: Annotated[User, Depends(get_current_user)],
    service: Annotated[DoubtEngineService, Depends(get_doubt_service)],
) -> DoubtAnalysisResponse:
    """Analyze a student doubt (from voice transcription or text entry).

    Extracts subject, topic, intent, and checks if clarification is needed.
    Never hallucinates or invents missing context.
    """
    clean_text = request.text.strip()
    if not clean_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Doubt text cannot be empty or whitespace.",
        )

    logger.info("Analyzing doubt for user=%s (len=%d chars)", user.id, len(clean_text))

    res = await service.analyze_doubt(
        text=clean_text,
        language_hint=request.language_hint,
        context_history=request.context_history,
    )

    return DoubtAnalysisResponse(
        ok=True,
        analysis=res.analysis.to_dict(),
        fallback_used=res.fallback_used,
        primary_provider=res.primary_provider,
        attempts=[
            {
                "provider": a.provider,
                "success": a.success,
                "latency_ms": a.latency_ms,
                "error": a.error,
            }
            for a in res.attempts
        ],
        ai_enhanced=res.analysis.ai_enhanced,
    )


@router.post(
    "/clarify",
    response_model=DoubtAnalysisResponse,
    summary="Incorporate student clarification answer",
)
async def clarify_doubt(
    request: DoubtClarifyRequest,
    user: Annotated[User, Depends(get_current_user)],
    service: Annotated[DoubtEngineService, Depends(get_doubt_service)],
) -> DoubtAnalysisResponse:
    """Incorporate student's clarification response into the updated doubt understanding."""
    clean_orig = request.original_text.strip()
    clean_ans = request.student_answer.strip()
    if not clean_orig or not clean_ans:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Original text and student answer must not be empty.",
        )

    logger.info("Clarifying doubt for user=%s", user.id)

    res = await service.clarify_doubt(
        original_text=clean_orig,
        clarification_question=request.clarification_question,
        student_answer=clean_ans,
        previous_analysis=request.previous_analysis,
    )

    return DoubtAnalysisResponse(
        ok=True,
        analysis=res.analysis.to_dict(),
        fallback_used=res.fallback_used,
        primary_provider=res.primary_provider,
        attempts=[
            {
                "provider": a.provider,
                "success": a.success,
                "latency_ms": a.latency_ms,
                "error": a.error,
            }
            for a in res.attempts
        ],
        ai_enhanced=res.analysis.ai_enhanced,
    )


@router.post(
    "/explain",
    response_model=ConceptExplanationResponse,
    summary="Optional student-friendly concept explanation",
)
async def explain_concept(
    request: ConceptExplanationRequest,
    _user: Annotated[User, Depends(get_current_user)],
    service: Annotated[DoubtEngineService, Depends(get_doubt_service)],
) -> ConceptExplanationResponse:
    """Provide a gentle, student-controlled conceptual explanation of a doubt or topic."""
    clean_topic = request.topic.strip()
    if not clean_topic:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Topic cannot be empty.",
        )

    res = await service.explain_concept(
        topic=clean_topic,
        context=request.context,
        language=request.language,
    )

    return ConceptExplanationResponse(
        ok=True,
        explanation=res.explanation.to_dict(),
        fallback_used=res.fallback_used,
        attempts=[
            {
                "provider": a.provider,
                "success": a.success,
                "latency_ms": a.latency_ms,
                "error": a.error,
            }
            for a in res.attempts
        ],
    )


@router.post(
    "/preview",
    response_model=TeacherReadyPreviewResponse,
    summary="Preview and edit teacher-ready doubt before confirmation",
)
async def preview_teacher_ready(
    request: TeacherReadyPreviewRequest,
    _user: Annotated[User, Depends(get_current_user)],
) -> TeacherReadyPreviewResponse:
    """Format and validate teacher-ready question for final student review and confirmation."""
    clean_orig = request.original_text.strip()
    clean_title = request.structured_title.strip()
    clean_q = request.structured_question.strip()

    if not clean_orig or not clean_title or not clean_q:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Original text, title, and question must not be empty.",
        )

    doubt = TeacherReadyDoubt(
        original_text=clean_orig,
        structured_title=clean_title,
        structured_question=clean_q,
        subject=request.subject,
        topic=request.topic,
        subtopic=request.subtopic,
        context_notes=request.context_notes,
        detected_language=request.detected_language,
        confirmed_by_student=request.confirmed_by_student,
        is_anonymous=request.is_anonymous,
    )

    return TeacherReadyPreviewResponse(
        ok=True,
        doubt=doubt.to_dict(),
        ready_for_submission=request.confirmed_by_student,
    )


@router.get(
    "/status",
    response_model=LLMStatusResponse,
    summary="Honest runtime status of configured LLM providers",
)
def llm_status(
    _user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LLMStatusResponse:
    """Return runtime configuration status of LLM providers and fallback availability."""
    service = DoubtEngineService.from_settings(settings)
    status_data = service.get_status()
    return LLMStatusResponse(
        providers=status_data["providers"],
        any_external_configured=status_data["any_external_configured"],
        fallback_available=status_data["fallback_available"],
        active_primary=status_data["active_primary"],
    )
