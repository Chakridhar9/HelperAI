"""Doubt Engine orchestrator coordinating Gemini, Groq, and deterministic fallback."""

import asyncio
from dataclasses import dataclass, field
import logging
import time
from typing import Any

from app.core.config import Settings
from app.services.doubt.base import (
    ConceptExplanation,
    DoubtAnalysis,
    LLMError,
    LLMProvider,
    TeacherReadyDoubt,
)
from app.services.doubt.fallback import DeterministicFallbackProvider
from app.services.doubt.gemini import GeminiLLMProvider
from app.services.doubt.groq import GroqLLMProvider

logger = logging.getLogger("helperai.doubt.service")


@dataclass
class DoubtAttempt:
    provider: str
    success: bool
    latency_ms: int
    error: str | None = None


@dataclass
class DoubtServiceResponse:
    analysis: DoubtAnalysis
    attempts: list[DoubtAttempt]
    fallback_used: bool
    primary_provider: str


@dataclass
class ExplanationServiceResponse:
    explanation: ConceptExplanation
    attempts: list[DoubtAttempt]
    fallback_used: bool


class DoubtEngineService:
    """Coordinates AI doubt understanding with robust multi-provider fallback."""

    def __init__(
        self,
        providers: list[LLMProvider],
        deterministic_fallback: LLMProvider | None = None,
        max_retries_per_provider: int = 1,
    ) -> None:
        self.providers = providers
        self.fallback = deterministic_fallback or DeterministicFallbackProvider()
        self.max_retries = max_retries_per_provider

    @classmethod
    def from_settings(cls, settings: Settings) -> "DoubtEngineService":
        """Build provider list based on configured API keys and settings."""
        providers: list[LLMProvider] = []

        preferred = (settings.doubt_ai_provider or "auto").lower()

        gemini = GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
        )
        groq = GroqLLMProvider(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
        )

        if preferred == "gemini":
            providers.extend([gemini, groq])
        elif preferred == "groq":
            providers.extend([groq, gemini])
        else:  # "auto"
            providers.extend([gemini, groq])

        fallback = DeterministicFallbackProvider()
        return cls(providers=providers, deterministic_fallback=fallback)

    def configured_providers(self) -> list[LLMProvider]:
        """Return configured external AI providers."""
        return [p for p in self.providers if p.is_configured()]

    async def analyze_doubt(
        self,
        text: str,
        language_hint: str = "auto",
        context_history: list[dict[str, str]] | None = None,
    ) -> DoubtServiceResponse:
        """Analyze student doubt using the best available provider with deterministic fallback."""
        active_providers = self.configured_providers()
        attempts: list[DoubtAttempt] = []
        fallback_used = False

        # 1. Try configured external LLM providers in order
        for idx, provider in enumerate(active_providers):
            started = time.perf_counter()
            try:
                analysis = await provider.analyze_doubt(
                    text=text,
                    language_hint=language_hint,
                    context_history=context_history,
                )
                latency = int((time.perf_counter() - started) * 1000)
                attempts.append(DoubtAttempt(provider=provider.name, success=True, latency_ms=latency))
                return DoubtServiceResponse(
                    analysis=analysis,
                    attempts=attempts,
                    fallback_used=idx > 0,
                    primary_provider=provider.name,
                )
            except Exception as exc:
                latency = int((time.perf_counter() - started) * 1000)
                logger.warning("Provider '%s' failed to analyze doubt: %s", provider.name, exc)
                attempts.append(
                    DoubtAttempt(
                        provider=provider.name,
                        success=False,
                        latency_ms=latency,
                        error=str(exc),
                    )
                )

        # 2. Deterministic fallback (always runs if external providers fail or are unconfigured)
        fallback_used = True
        started = time.perf_counter()
        analysis = await self.fallback.analyze_doubt(
            text=text,
            language_hint=language_hint,
            context_history=context_history,
        )
        latency = int((time.perf_counter() - started) * 1000)
        attempts.append(DoubtAttempt(provider=self.fallback.name, success=True, latency_ms=latency))

        return DoubtServiceResponse(
            analysis=analysis,
            attempts=attempts,
            fallback_used=fallback_used,
            primary_provider=self.fallback.name,
        )

    async def clarify_doubt(
        self,
        original_text: str,
        clarification_question: str,
        student_answer: str,
        previous_analysis: dict[str, Any] | None = None,
    ) -> DoubtServiceResponse:
        """Incorporate student clarification answer into the doubt understanding."""
        active_providers = self.configured_providers()
        attempts: list[DoubtAttempt] = []
        fallback_used = False

        for idx, provider in enumerate(active_providers):
            started = time.perf_counter()
            try:
                analysis = await provider.clarify_doubt(
                    original_text=original_text,
                    clarification_question=clarification_question,
                    student_answer=student_answer,
                    previous_analysis=previous_analysis,
                )
                latency = int((time.perf_counter() - started) * 1000)
                attempts.append(DoubtAttempt(provider=provider.name, success=True, latency_ms=latency))
                return DoubtServiceResponse(
                    analysis=analysis,
                    attempts=attempts,
                    fallback_used=idx > 0,
                    primary_provider=provider.name,
                )
            except Exception as exc:
                latency = int((time.perf_counter() - started) * 1000)
                logger.warning("Provider '%s' failed on clarification: %s", provider.name, exc)
                attempts.append(
                    DoubtAttempt(
                        provider=provider.name,
                        success=False,
                        latency_ms=latency,
                        error=str(exc),
                    )
                )

        # Fallback
        fallback_used = True
        started = time.perf_counter()
        analysis = await self.fallback.clarify_doubt(
            original_text=original_text,
            clarification_question=clarification_question,
            student_answer=student_answer,
            previous_analysis=previous_analysis,
        )
        latency = int((time.perf_counter() - started) * 1000)
        attempts.append(DoubtAttempt(provider=self.fallback.name, success=True, latency_ms=latency))

        return DoubtServiceResponse(
            analysis=analysis,
            attempts=attempts,
            fallback_used=fallback_used,
            primary_provider=self.fallback.name,
        )

    async def explain_concept(
        self,
        topic: str,
        context: str | None = None,
        language: str = "en",
    ) -> ExplanationServiceResponse:
        """Generate a student-friendly explanation of the concept."""
        active_providers = self.configured_providers()
        attempts: list[DoubtAttempt] = []
        fallback_used = False

        for idx, provider in enumerate(active_providers):
            started = time.perf_counter()
            try:
                explanation = await provider.explain_concept(
                    topic=topic,
                    context=context,
                    language=language,
                )
                latency = int((time.perf_counter() - started) * 1000)
                attempts.append(DoubtAttempt(provider=provider.name, success=True, latency_ms=latency))
                return ExplanationServiceResponse(
                    explanation=explanation,
                    attempts=attempts,
                    fallback_used=idx > 0,
                )
            except Exception as exc:
                latency = int((time.perf_counter() - started) * 1000)
                logger.warning("Provider '%s' failed concept explanation: %s", provider.name, exc)
                attempts.append(
                    DoubtAttempt(
                        provider=provider.name,
                        success=False,
                        latency_ms=latency,
                        error=str(exc),
                    )
                )

        fallback_used = True
        started = time.perf_counter()
        explanation = await self.fallback.explain_concept(
            topic=topic,
            context=context,
            language=language,
        )
        latency = int((time.perf_counter() - started) * 1000)
        attempts.append(DoubtAttempt(provider=self.fallback.name, success=True, latency_ms=latency))

        return ExplanationServiceResponse(
            explanation=explanation,
            attempts=attempts,
            fallback_used=fallback_used,
        )

    def get_status(self) -> dict[str, Any]:
        """Report honest status of AI providers and fallback availability."""
        providers_status = {}
        for p in self.providers:
            providers_status[p.name] = {
                "configured": p.is_configured(),
                "status": "ready" if p.is_configured() else "unconfigured — API key not set",
            }
        providers_status[self.fallback.name] = {
            "configured": True,
            "status": "ready — local deterministic fallback",
        }
        any_external = bool(self.configured_providers())
        return {
            "providers": providers_status,
            "any_external_configured": any_external,
            "fallback_available": True,
            "active_primary": self.configured_providers()[0].name if any_external else self.fallback.name,
        }
