"""Doubt understanding, clarification, and teacher-ready formulation package."""

from app.services.doubt.base import (
    ConceptExplanation,
    DoubtAnalysis,
    LLMError,
    LLMMalformedResponseError,
    LLMProvider,
    LLMProviderUnavailableError,
    LLMUnconfiguredError,
    TeacherReadyDoubt,
)
from app.services.doubt.fallback import DeterministicFallbackProvider
from app.services.doubt.gemini import GeminiLLMProvider
from app.services.doubt.groq import GroqLLMProvider
from app.services.doubt.service import (
    DoubtAttempt,
    DoubtEngineService,
    DoubtServiceResponse,
    ExplanationServiceResponse,
)

__all__ = [
    "ConceptExplanation",
    "DeterministicFallbackProvider",
    "DoubtAnalysis",
    "DoubtAttempt",
    "DoubtEngineService",
    "DoubtServiceResponse",
    "ExplanationServiceResponse",
    "GeminiLLMProvider",
    "GroqLLMProvider",
    "LLMError",
    "LLMMalformedResponseError",
    "LLMProvider",
    "LLMProviderUnavailableError",
    "LLMUnconfiguredError",
    "TeacherReadyDoubt",
]
