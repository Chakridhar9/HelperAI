"""Core data contracts, exceptions, and base interface for AI doubt analysis."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class LLMError(Exception):
    """Base exception for LLM provider errors."""

    def __init__(self, message: str, provider: str = "unknown", retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.retryable = retryable


class LLMUnconfiguredError(LLMError):
    """Raised when an LLM provider is requested but its API key is not configured."""


class LLMProviderUnavailableError(LLMError):
    """Raised when an LLM provider endpoint is unreachable or times out."""


class LLMMalformedResponseError(LLMError):
    """Raised when an LLM provider returns non-JSON or invalid schema."""


@dataclass
class DoubtAnalysis:
    """Structured understanding of a student doubt."""

    original_text: str
    detected_language: str  # "en", "te", "te-en", "hi", etc.
    subject: str | None
    topic: str | None
    subtopic: str | None
    context: str | None
    student_intent: str
    missing_information: list[str] = field(default_factory=list)
    confidence_score: float = 0.8
    needs_clarification: bool = False
    clarification_question: str | None = None
    suggested_clarification_options: list[str] = field(default_factory=list)
    structured_title: str = ""
    structured_question: str = ""
    context_notes: str | None = None
    ai_enhanced: bool = True
    provider: str = "unknown"
    latency_ms: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_text": self.original_text,
            "detected_language": self.detected_language,
            "subject": self.subject,
            "topic": self.topic,
            "subtopic": self.subtopic,
            "context": self.context,
            "student_intent": self.student_intent,
            "missing_information": self.missing_information,
            "confidence_score": self.confidence_score,
            "needs_clarification": self.needs_clarification,
            "clarification_question": self.clarification_question,
            "suggested_clarification_options": self.suggested_clarification_options,
            "structured_title": self.structured_title,
            "structured_question": self.structured_question,
            "context_notes": self.context_notes,
            "ai_enhanced": self.ai_enhanced,
            "provider": self.provider,
            "latency_ms": self.latency_ms,
            "warnings": self.warnings,
        }


@dataclass
class ConceptExplanation:
    """Student-friendly conceptual explanation of a doubt or topic."""

    topic: str
    explanation: str
    key_points: list[str] = field(default_factory=list)
    example: str | None = None
    analogy: str | None = None
    provider: str = "unknown"
    latency_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "explanation": self.explanation,
            "key_points": self.key_points,
            "example": self.example,
            "analogy": self.analogy,
            "provider": self.provider,
            "latency_ms": self.latency_ms,
        }


@dataclass
class TeacherReadyDoubt:
    """Finalized teacher-ready question confirmed or edited by the student."""

    original_text: str
    structured_title: str
    structured_question: str
    subject: str | None
    topic: str | None
    subtopic: str | None
    context_notes: str | None
    detected_language: str
    confirmed_by_student: bool = False
    is_anonymous: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_text": self.original_text,
            "structured_title": self.structured_title,
            "structured_question": self.structured_question,
            "subject": self.subject,
            "topic": self.topic,
            "subtopic": self.subtopic,
            "context_notes": self.context_notes,
            "detected_language": self.detected_language,
            "confirmed_by_student": self.confirmed_by_student,
            "is_anonymous": self.is_anonymous,
        }


class LLMProvider(ABC):
    """Abstract base provider for LLM doubt understanding and clarification."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g., 'gemini', 'groq', 'deterministic')."""

    @abstractmethod
    def is_configured(self) -> bool:
        """True if credentials/configuration are present."""

    @abstractmethod
    async def analyze_doubt(
        self,
        text: str,
        language_hint: str = "auto",
        context_history: list[dict[str, str]] | None = None,
    ) -> DoubtAnalysis:
        """Analyze a student's raw doubt and extract structured intent."""

    @abstractmethod
    async def clarify_doubt(
        self,
        original_text: str,
        clarification_question: str,
        student_answer: str,
        previous_analysis: dict[str, Any] | None = None,
    ) -> DoubtAnalysis:
        """Incorporate the student's clarification response into an updated understanding."""

    @abstractmethod
    async def explain_concept(
        self,
        topic: str,
        context: str | None = None,
        language: str = "en",
    ) -> ConceptExplanation:
        """Provide a simple, student-friendly explanation of the underlying concept."""
