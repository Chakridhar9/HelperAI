"""Stage 5 tests: AI doubt understanding, clarification engine, multilingual support, and fallback.

Covers all 20+ required test scenarios:
- Clear questions requiring no clarification
- Ambiguous questions requiring clarification
- Missing context detection
- Telugu script input & Telugu-English code-mixing preservation
- Empty and ultra-short inputs
- Provider error handling (timeout, rate limit, malformed JSON)
- Missing API keys (deterministic fallback)
- Hallucination prevention (does not invent context)
- Iterative clarification loop
- Optional concept explanation
- Student edits and final confirmation
- Full API endpoint integration with auth & validation
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.doubt import (
    ConceptExplanation,
    DeterministicFallbackProvider,
    DoubtAnalysis,
    DoubtEngineService,
    GeminiLLMProvider,
    GroqLLMProvider,
    LLMMalformedResponseError,
    LLMProviderUnavailableError,
    LLMUnconfiguredError,
    TeacherReadyDoubt,
)


# ---------------------------------------------------------------------------
# Fixtures & Helpers
# ---------------------------------------------------------------------------

@pytest.fixture()
def client_with_settings(tmp_path):
    """Factory: create TestClient with per-test settings override and isolated DB."""
    _created: list[TestClient] = []

    def _make(extra_settings: dict = None):
        db_file = tmp_path / f"test_stage5_{uuid.uuid4().hex[:8]}.db"
        kw = {
            "app_env": "test",
            "database_url": f"sqlite:///{db_file}",
            "_env_file": None,
        }
        if extra_settings:
            kw.update(extra_settings)
        settings = Settings(**kw)
        app = create_app(settings_override=settings)
        client = TestClient(app)
        client.__enter__()
        _created.append(client)
        return client, settings

    yield _make

    for c in _created:
        try:
            c.__exit__(None, None, None)
        except Exception:
            pass


def _register_and_token(client: TestClient) -> str:
    """Register a student and return JWT access token."""
    res = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Stage 5 Student",
            "email": f"student_{uuid.uuid4().hex[:8]}@test.com",
            "password": "Password123!",
            "role": "student",
        },
    )
    return res.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Test Group 1: Deterministic Fallback Logic (Keyless)
# ---------------------------------------------------------------------------

class TestDeterministicFallback:
    """Tests the local deterministic heuristic provider that operates without API keys."""

    @pytest.fixture()
    def fallback(self):
        return DeterministicFallbackProvider()

    def test_01_clear_english_question_no_clarification(self, fallback):
        """Scenario 1: A specific, clear technical question should NOT ask unnecessary clarification."""
        text = "Why does recursion cause a stack overflow error if the base case is omitted?"
        res = asyncio.run(fallback.analyze_doubt(text))
        assert res.subject == "Computer Science"
        assert res.topic == "Recursion"
        assert res.needs_clarification is False
        assert res.clarification_question is None
        assert "stack overflow" in res.structured_question.lower()
        assert res.ai_enhanced is False
        assert res.provider == "deterministic_fallback"

    def test_02_ambiguous_question_triggers_clarification(self, fallback):
        """Scenario 2: Highly generic/ambiguous doubt must trigger a single clarification question."""
        text = "my code is not working help"
        res = asyncio.run(fallback.analyze_doubt(text))
        assert res.needs_clarification is True
        assert res.clarification_question is not None
        assert "programming language" in res.clarification_question.lower()
        assert len(res.suggested_clarification_options) > 0
        assert "Python" in res.suggested_clarification_options

    def test_03_missing_context_triggers_clarification(self, fallback):
        """Scenario 3: Input mentions error with no topic or language."""
        text = "getting syntax error"
        res = asyncio.run(fallback.analyze_doubt(text))
        assert res.needs_clarification is True
        assert res.clarification_question is not None

    def test_04_telugu_script_input_preserved_and_detected(self, fallback):
        """Scenario 4: Telugu script input is preserved verbatim and detected as 'te'."""
        text = "రికర్షన్ లో బేస్ కేస్ ఎందుకు అవసరం?"
        res = asyncio.run(fallback.analyze_doubt(text))
        assert res.detected_language in ("te", "te-en")
        assert res.original_text == text
        # Original text preserved in structured question
        assert text in res.structured_question

    def test_05_telugu_english_code_mixing_detected(self, fallback):
        """Scenario 5: Code-mixed input (Telugu + English romanized) is recognized as 'te-en'."""
        text = "Recursion lo base case pettakapothe enduku stack overflow avtundi?"
        res = asyncio.run(fallback.analyze_doubt(text))
        assert res.detected_language == "te-en"
        assert res.topic == "Recursion"
        assert res.original_text == text
        assert "Recursion" in res.structured_question

    def test_06_empty_input_handling(self, fallback):
        """Scenario 6: Empty input gives a polite prompt to provide details."""
        res = asyncio.run(fallback.analyze_doubt(""))
        assert res.needs_clarification is True
        assert res.confidence_score == 0.0

    def test_07_very_short_input_triggers_clarification(self, fallback):
        """Scenario 7: Single-word or ultra-short input prompts student for context."""
        text = "idk"
        res = asyncio.run(fallback.analyze_doubt(text))
        assert res.needs_clarification is True
        assert res.clarification_question is not None

    def test_08_clarification_loop_updates_understanding(self, fallback):
        """Scenario 8: Student answers clarification -> clarification gate clears and question is enriched."""
        original = "code is failing"
        question = "Which programming language are you using and what error do you see?"
        answer = "I am in Python trying to calculate factorial and getting RecursionError."

        res = asyncio.run(
            fallback.clarify_doubt(
                original_text=original,
                clarification_question=question,
                student_answer=answer,
            )
        )
        assert res.needs_clarification is False
        assert res.clarification_question is None
        assert res.topic == "Recursion"
        assert original in res.structured_question
        assert answer in res.structured_question

    def test_09_concept_explanation_generation(self, fallback):
        """Scenario 9: Optional concept explanation produces structured educational scaffold."""
        exp = asyncio.run(fallback.explain_concept("Recursion", language="en"))
        assert exp.topic == "Recursion"
        assert len(exp.explanation) > 20
        assert len(exp.key_points) >= 3
        assert exp.analogy is not None

    def test_10_concept_explanation_telugu(self, fallback):
        """Scenario 10: Concept explanation in Telugu produces bilingual guidance."""
        exp = asyncio.run(fallback.explain_concept("Recursion", language="te"))
        assert "gurinchi" in exp.explanation.lower() or "concept" in exp.explanation.lower()

    def test_11_hallucination_prevention_no_invented_context(self, fallback):
        """Scenario 11: Fallback never invents missing academic context; uses null when unknown."""
        text = "How does photosynthesis convert light energy into chemical energy in plants?"
        res = asyncio.run(fallback.analyze_doubt(text))
        assert res.subject == "Biology"
        assert res.topic == "Physiology"
        # Does NOT invent code or irrelevant CS contexts
        assert "python" not in res.structured_question.lower()
        assert "recursion" not in res.structured_question.lower()


# ---------------------------------------------------------------------------
# Test Group 2: Gemini Provider Adapter Mocks
# ---------------------------------------------------------------------------

class TestGeminiProvider:
    """Unit tests for Gemini LLM provider adapter."""

    def test_12_gemini_unconfigured_raises_error(self):
        """Scenario 12: Unconfigured Gemini provider raises LLMUnconfiguredError."""
        provider = GeminiLLMProvider(api_key="")
        assert provider.is_configured() is False
        with pytest.raises(LLMUnconfiguredError):
            asyncio.run(provider.analyze_doubt("test question"))

    def test_13_gemini_timeout_handled(self):
        """Scenario 13: HTTP timeout is translated to LLMProviderUnavailableError with retryable=True."""
        provider = GeminiLLMProvider(api_key="mock-key")
        with patch("httpx.AsyncClient.post", side_effect=httpx.TimeoutException("Timeout")):
            with pytest.raises(LLMProviderUnavailableError) as exc_info:
                asyncio.run(provider.analyze_doubt("test question"))
            assert exc_info.value.retryable is True

    def test_14_gemini_rate_limit_handled(self):
        """Scenario 14: HTTP 429 is translated to retryable LLMProviderUnavailableError."""
        provider = GeminiLLMProvider(api_key="mock-key")
        mock_resp = MagicMock(status_code=429, text="Rate limit exceeded")
        with patch("httpx.AsyncClient.post", return_value=mock_resp):
            with pytest.raises(LLMProviderUnavailableError) as exc_info:
                asyncio.run(provider.analyze_doubt("test question"))
            assert "rate limit" in str(exc_info.value).lower()
            assert exc_info.value.retryable is True

    def test_15_gemini_malformed_json_raises_error(self):
        """Scenario 15: Non-JSON LLM response raises LLMMalformedResponseError."""
        provider = GeminiLLMProvider(api_key="mock-key")
        mock_resp = MagicMock(
            status_code=200,
            json=MagicMock(return_value={"candidates": [{"content": {"parts": [{"text": "not valid json"}]}}]}),
        )
        with patch("httpx.AsyncClient.post", return_value=mock_resp):
            with pytest.raises(LLMMalformedResponseError):
                asyncio.run(provider.analyze_doubt("test question"))

    def test_16_gemini_success_mock(self):
        """Scenario 16: Valid JSON response from Gemini is correctly mapped to DoubtAnalysis."""
        provider = GeminiLLMProvider(api_key="mock-key")
        gemini_output = {
            "detected_language": "en",
            "subject": "Mathematics",
            "topic": "Calculus",
            "subtopic": "Chain Rule",
            "context": "composite function differentiation",
            "student_intent": "How to apply chain rule on sin(x^2)",
            "missing_information": [],
            "confidence_score": 0.95,
            "needs_clarification": False,
            "clarification_question": None,
            "suggested_clarification_options": [],
            "structured_title": "Doubt on Chain Rule Application",
            "structured_question": "How do we apply the chain rule when differentiating sin(x^2)?",
            "context_notes": "Student understands basic derivatives but is confused by composite terms.",
        }
        mock_resp = MagicMock(
            status_code=200,
            json=MagicMock(
                return_value={
                    "candidates": [
                        {"content": {"parts": [{"text": str(gemini_output).replace("'", '"').replace("False", "false").replace("None", "null")}]}}
                    ]
                }
            ),
        )
        with patch("httpx.AsyncClient.post", return_value=mock_resp):
            res = asyncio.run(provider.analyze_doubt("How to apply chain rule on sin(x^2)?"))
            assert res.subject == "Mathematics"
            assert res.topic == "Calculus"
            assert res.confidence_score == 0.95
            assert res.needs_clarification is False
            assert res.provider == "gemini"


# ---------------------------------------------------------------------------
# Test Group 3: Groq Provider Adapter Mocks
# ---------------------------------------------------------------------------

class TestGroqProvider:
    """Unit tests for Groq LLM provider adapter."""

    def test_17_groq_unconfigured_raises_error(self):
        """Scenario 17: Unconfigured Groq provider raises LLMUnconfiguredError."""
        provider = GroqLLMProvider(api_key="")
        assert provider.is_configured() is False
        with pytest.raises(LLMUnconfiguredError):
            asyncio.run(provider.analyze_doubt("test question"))

    def test_18_groq_timeout_handled(self):
        """Scenario 18: Groq timeout is translated to LLMProviderUnavailableError."""
        provider = GroqLLMProvider(api_key="mock-key")
        with patch("httpx.AsyncClient.post", side_effect=httpx.TimeoutException("Timeout")):
            with pytest.raises(LLMProviderUnavailableError):
                asyncio.run(provider.analyze_doubt("test question"))

    def test_19_groq_success_mock(self):
        """Scenario 19: Valid Groq response parsed correctly."""
        provider = GroqLLMProvider(api_key="mock-key")
        groq_json = {
            "detected_language": "te-en",
            "subject": "Computer Science",
            "topic": "Recursion",
            "subtopic": "Base Condition",
            "context": "Python recursion",
            "student_intent": "Understanding when base case triggers",
            "missing_information": [],
            "confidence_score": 0.92,
            "needs_clarification": False,
            "clarification_question": None,
            "suggested_clarification_options": [],
            "structured_title": "Recursion Base Case Clarification",
            "structured_question": "In Python recursion, how does the call stack unwind after hitting the base case?",
            "context_notes": "Student asked in Telugu-English.",
        }
        mock_resp = MagicMock(
            status_code=200,
            json=MagicMock(
                return_value={
                    "choices": [{"message": {"content": str(groq_json).replace("'", '"').replace("False", "false").replace("None", "null")}}]
                }
            ),
        )
        with patch("httpx.AsyncClient.post", return_value=mock_resp):
            res = asyncio.run(provider.analyze_doubt("Recursion lo base case taruvata call stack ela untundi?"))
            assert res.subject == "Computer Science"
            assert res.detected_language == "te-en"
            assert res.provider == "groq"


# ---------------------------------------------------------------------------
# Test Group 4: Orchestrator Fallback Chains
# ---------------------------------------------------------------------------

class TestDoubtEngineOrchestrator:
    """Tests DoubtEngineService fallback behavior."""

    def test_20_no_api_keys_uses_deterministic_fallback(self):
        """Scenario 20: With zero API keys, service transparently uses deterministic fallback."""
        settings = Settings(gemini_api_key="", groq_api_key="", _env_file=None)
        service = DoubtEngineService.from_settings(settings)
        res = asyncio.run(service.analyze_doubt("What is Newton's third law of motion?"))
        assert res.fallback_used is True
        assert res.primary_provider == "deterministic_fallback"
        assert res.analysis.subject == "Physics"
        assert res.analysis.topic == "Mechanics"

    def test_21_primary_failure_falls_back_to_secondary(self):
        """Scenario 21: If Gemini fails, Groq seamlessly answers without user disruption."""
        gemini = GeminiLLMProvider(api_key="key1")
        groq = GroqLLMProvider(api_key="key2")
        service = DoubtEngineService(providers=[gemini, groq])

        groq_result = DoubtAnalysis(
            original_text="What is a binary search tree?",
            detected_language="en",
            subject="Computer Science",
            topic="Data Structures",
            subtopic="Binary Tree",
            context=None,
            student_intent="Explain BST properties",
            needs_clarification=False,
            structured_title="Binary Search Tree Query",
            structured_question="What are the fundamental properties of a binary search tree?",
            ai_enhanced=True,
            provider="groq",
        )

        with patch.object(gemini, "analyze_doubt", side_effect=LLMProviderUnavailableError("Gemini down")):
            with patch.object(groq, "analyze_doubt", new=AsyncMock(return_value=groq_result)):
                res = asyncio.run(service.analyze_doubt("What is a binary search tree?"))
                assert res.fallback_used is True
                assert res.analysis.provider == "groq"
                assert len(res.attempts) == 2
                assert res.attempts[0].success is False
                assert res.attempts[1].success is True

    def test_22_all_external_fail_falls_back_to_deterministic(self):
        """Scenario 22: If all external LLMs fail, deterministic fallback completes the request."""
        gemini = GeminiLLMProvider(api_key="key1")
        groq = GroqLLMProvider(api_key="key2")
        service = DoubtEngineService(providers=[gemini, groq])

        with patch.object(gemini, "analyze_doubt", side_effect=LLMProviderUnavailableError("Gemini down")):
            with patch.object(groq, "analyze_doubt", side_effect=LLMProviderUnavailableError("Groq down")):
                res = asyncio.run(service.analyze_doubt("Explain the concept of derivatives in calculus"))
                assert res.fallback_used is True
                assert res.analysis.provider == "deterministic_fallback"
                assert res.analysis.subject == "Mathematics"
                assert res.analysis.topic == "Calculus"


# ---------------------------------------------------------------------------
# Test Group 5: API Endpoints Integration (Auth & Validation)
# ---------------------------------------------------------------------------

class TestDoubtEndpoints:
    """Integration tests for FastAPI endpoints under /api/v1/doubt."""

    def test_23_analyze_endpoint_requires_auth(self, client_with_settings):
        """Scenario 23: Unauthenticated access to /analyze is rejected (401/403)."""
        client, _ = client_with_settings()
        resp = client.post("/api/v1/doubt/analyze", json={"text": "How does recursion work?"})
        assert resp.status_code in (401, 403)

    def test_24_analyze_endpoint_empty_text_returns_422(self, client_with_settings):
        """Scenario 24: Empty text returns 422 Unprocessable Entity."""
        client, _ = client_with_settings()
        token = _register_and_token(client)
        resp = client.post(
            "/api/v1/doubt/analyze",
            headers=_auth(token),
            json={"text": "   "},
        )
        assert resp.status_code == 422

    def test_25_analyze_endpoint_success_keyless(self, client_with_settings):
        """Scenario 25: Valid analyze request works cleanly in keyless mode."""
        client, _ = client_with_settings()
        token = _register_and_token(client)
        resp = client.post(
            "/api/v1/doubt/analyze",
            headers=_auth(token),
            json={"text": "Why do we need a base case in recursion?", "language_hint": "en"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["analysis"]["topic"] == "Recursion"
        assert body["fallback_used"] is True  # Keyless mode used deterministic fallback

    def test_26_clarify_endpoint_updates_doubt(self, client_with_settings):
        """Scenario 26: Submitting clarification updates the doubt analysis."""
        client, _ = client_with_settings()
        token = _register_and_token(client)
        resp = client.post(
            "/api/v1/doubt/clarify",
            headers=_auth(token),
            json={
                "original_text": "my code is failing",
                "clarification_question": "Which language and error?",
                "student_answer": "In Python, getting recursion limit exceeded in factorial function.",
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["analysis"]["needs_clarification"] is False
        assert "factorial" in body["analysis"]["structured_question"].lower()

    def test_27_explain_endpoint_returns_explanation(self, client_with_settings):
        """Scenario 27: Optional concept explanation endpoint returns structured guide."""
        client, _ = client_with_settings()
        token = _register_and_token(client)
        resp = client.post(
            "/api/v1/doubt/explain",
            headers=_auth(token),
            json={"topic": "Recursion", "language": "en"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["explanation"]["topic"] == "Recursion"
        assert len(body["explanation"]["key_points"]) >= 3

    def test_28_preview_endpoint_allows_student_edits_and_confirm(self, client_with_settings):
        """Scenario 28: Student reviews and edits doubt before confirming ready for teacher."""
        client, _ = client_with_settings()
        token = _register_and_token(client)

        payload = {
            "original_text": "recursion lo base case enduku pettali?",
            "structured_title": "Student Edited: Purpose of Base Case in Recursion",
            "structured_question": "Why is a base condition necessary in recursive functions to prevent call stack overflow?",
            "subject": "Computer Science",
            "topic": "Recursion",
            "subtopic": "Base Case",
            "context_notes": "Student asked in Telugu-English.",
            "detected_language": "te-en",
            "confirmed_by_student": True,
            "is_anonymous": True,
        }
        resp = client.post(
            "/api/v1/doubt/preview",
            headers=_auth(token),
            json=payload,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["ready_for_submission"] is True
        assert body["doubt"]["is_anonymous"] is True
        assert body["doubt"]["structured_title"] == payload["structured_title"]

    def test_29_status_endpoint_reports_honest_providers(self, client_with_settings):
        """Scenario 29: Status endpoint truthfully reports provider configuration."""
        client, _ = client_with_settings({"gemini_api_key": "", "groq_api_key": ""})
        token = _register_and_token(client)
        resp = client.get("/api/v1/doubt/status", headers=_auth(token))
        assert resp.status_code == 200
        body = resp.json()
        assert body["any_external_configured"] is False
        assert body["fallback_available"] is True
        assert body["active_primary"] == "deterministic_fallback"
