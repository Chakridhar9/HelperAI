"""Google Gemini LLM provider for doubt understanding, clarification, and explanation."""

import json
import logging
import time
from typing import Any

import httpx

from app.services.doubt.base import (
    ConceptExplanation,
    DoubtAnalysis,
    LLMMalformedResponseError,
    LLMProvider,
    LLMProviderUnavailableError,
    LLMUnconfiguredError,
)

logger = logging.getLogger("helperai.llm.gemini")

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SYSTEM_INSTRUCTION = """You are HelperAI's Doubt Understanding Engine, designed for Indian classroom students.
Your mission is to understand students' authentic doubts expressed in English, Telugu, or Telugu-English code-mixed speech/text,
and structure them into clear, teacher-ready questions while faithfully preserving the student's original meaning and intent.

Rules:
1. NEVER hallucinate or invent facts, code, or context the student did not mention.
2. If the student's question is reasonably clear, DO NOT interrogate them: set needs_clarification=false and clarification_question=null.
3. Only ask ONE clarification question if critical context is missing (e.g. "code not working" with zero language or error details).
4. Preserve the student's original doubt and phrasing. Never erase their language.
5. In structured_question, present what the student understands, what they are asking, and where the exact confusion lies.
6. Return ONLY a valid JSON object matching the requested schema.
"""


class GeminiLLMProvider(LLMProvider):
    """Gemini API provider for doubt structuring and intelligent clarification."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-1.5-flash",
        timeout_seconds: float = 12.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.timeout_seconds = timeout_seconds

    @property
    def name(self) -> str:
        return "gemini"

    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def _call_gemini(self, prompt: str) -> dict[str, Any]:
        """Send request to Gemini API and parse JSON response."""
        if not self.is_configured():
            raise LLMUnconfiguredError("GEMINI_API_KEY is not configured.", provider=self.name)

        url = f"{GEMINI_API_URL.format(model=self.model)}?key={self.api_key}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": f"{SYSTEM_INSTRUCTION}\n\nTask:\n{prompt}"}
                    ]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(url, json=payload)
        except httpx.TimeoutException as exc:
            raise LLMProviderUnavailableError(
                f"Gemini request timed out after {self.timeout_seconds}s.",
                provider=self.name,
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise LLMProviderUnavailableError(
                f"Gemini connection error: {exc}",
                provider=self.name,
                retryable=True,
            ) from exc

        if resp.status_code == 429:
            raise LLMProviderUnavailableError(
                "Gemini rate limit exceeded.", provider=self.name, retryable=True
            )
        if resp.status_code >= 500:
            raise LLMProviderUnavailableError(
                f"Gemini server error (HTTP {resp.status_code}).", provider=self.name, retryable=True
            )
        if resp.status_code != 200:
            raise LLMProviderUnavailableError(
                f"Gemini error HTTP {resp.status_code}: {resp.text[:300]}",
                provider=self.name,
                retryable=False,
            )

        try:
            data = resp.json()
            candidates = data.get("candidates", [])
            if not candidates:
                raise LLMMalformedResponseError("Gemini returned empty candidates.", provider=self.name)
            content_text = candidates[0]["content"]["parts"][0]["text"]
            return json.loads(content_text)
        except (KeyError, IndexError, json.JSONDecodeError) as exc:
            raise LLMMalformedResponseError(
                f"Failed to parse Gemini response as JSON: {exc}",
                provider=self.name,
            ) from exc

    async def analyze_doubt(
        self,
        text: str,
        language_hint: str = "auto",
        context_history: list[dict[str, str]] | None = None,
    ) -> DoubtAnalysis:
        started = time.perf_counter()
        prompt = (
            f"Analyze this student doubt:\n"
            f"Original doubt text: \"{text}\"\n"
            f"Language hint: \"{language_hint}\"\n\n"
            f"Extract and return a JSON object with keys:\n"
            f"- detected_language: 'en' | 'te' | 'te-en' | 'hi' | 'other'\n"
            f"- subject: string or null\n"
            f"- topic: string or null\n"
            f"- subtopic: string or null\n"
            f"- context: string or null\n"
            f"- student_intent: concise statement of what student wants to know\n"
            f"- missing_information: list of strings (empty if question is complete)\n"
            f"- confidence_score: float (0.0 to 1.0)\n"
            f"- needs_clarification: boolean (true ONLY if crucial context is missing)\n"
            f"- clarification_question: string or null (single simple question if needs_clarification is true)\n"
            f"- suggested_clarification_options: list of 2-4 strings or []\n"
            f"- structured_title: concise descriptive title for teacher (max 10 words)\n"
            f"- structured_question: well-framed question for teacher preserving student meaning\n"
            f"- context_notes: string or null"
        )

        raw = await self._call_gemini(prompt)
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        return DoubtAnalysis(
            original_text=text,
            detected_language=raw.get("detected_language", "en"),
            subject=raw.get("subject"),
            topic=raw.get("topic"),
            subtopic=raw.get("subtopic"),
            context=raw.get("context"),
            student_intent=raw.get("student_intent", text),
            missing_information=raw.get("missing_information", []),
            confidence_score=float(raw.get("confidence_score", 0.85)),
            needs_clarification=bool(raw.get("needs_clarification", False)),
            clarification_question=raw.get("clarification_question"),
            suggested_clarification_options=raw.get("suggested_clarification_options", []),
            structured_title=raw.get("structured_title", "Student Question"),
            structured_question=raw.get("structured_question", text),
            context_notes=raw.get("context_notes"),
            ai_enhanced=True,
            provider=self.name,
            latency_ms=elapsed_ms,
            warnings=[],
        )

    async def clarify_doubt(
        self,
        original_text: str,
        clarification_question: str,
        student_answer: str,
        previous_analysis: dict[str, Any] | None = None,
    ) -> DoubtAnalysis:
        started = time.perf_counter()
        prompt = (
            f"The student previously stated: \"{original_text}\"\n"
            f"AI asked clarification: \"{clarification_question}\"\n"
            f"Student replied: \"{student_answer}\"\n"
            f"Previous understanding: {json.dumps(previous_analysis or {})}\n\n"
            f"Update the doubt understanding with this new context. Usually, needs_clarification should now be false "
            f"unless the answer was completely irrelevant. Return the same JSON schema as analyze_doubt."
        )

        raw = await self._call_gemini(prompt)
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        return DoubtAnalysis(
            original_text=original_text,
            detected_language=raw.get("detected_language", "en"),
            subject=raw.get("subject"),
            topic=raw.get("topic"),
            subtopic=raw.get("subtopic"),
            context=raw.get("context"),
            student_intent=raw.get("student_intent", original_text),
            missing_information=raw.get("missing_information", []),
            confidence_score=float(raw.get("confidence_score", 0.9)),
            needs_clarification=bool(raw.get("needs_clarification", False)),
            clarification_question=raw.get("clarification_question"),
            suggested_clarification_options=raw.get("suggested_clarification_options", []),
            structured_title=raw.get("structured_title", "Student Question"),
            structured_question=raw.get("structured_question", original_text),
            context_notes=raw.get("context_notes", f"Student clarification: {student_answer}"),
            ai_enhanced=True,
            provider=self.name,
            latency_ms=elapsed_ms,
            warnings=[],
        )

    async def explain_concept(
        self,
        topic: str,
        context: str | None = None,
        language: str = "en",
    ) -> ConceptExplanation:
        started = time.perf_counter()
        prompt = (
            f"Provide a friendly, intuitive conceptual explanation for a student.\n"
            f"Topic: \"{topic}\"\n"
            f"Context: \"{context or 'General'}\"\n"
            f"Language: \"{language}\" (if 'te' or 'te-en', explain with natural bilingual English-Telugu phrasing).\n\n"
            f"Return a JSON object with keys:\n"
            f"- topic: string\n"
            f"- explanation: clear 2-3 paragraph explanation in student-friendly tone\n"
            f"- key_points: list of 3-4 bullet point strings\n"
            f"- example: string with simple real-world or code example\n"
            f"- analogy: string with intuitive relatable analogy"
        )

        raw = await self._call_gemini(prompt)
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        return ConceptExplanation(
            topic=raw.get("topic", topic),
            explanation=raw.get("explanation", f"Conceptual explanation of {topic}."),
            key_points=raw.get("key_points", []),
            example=raw.get("example"),
            analogy=raw.get("analogy"),
            provider=self.name,
            latency_ms=elapsed_ms,
        )
