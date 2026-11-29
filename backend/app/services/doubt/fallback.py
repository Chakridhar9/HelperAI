"""Deterministic local fallback for doubt understanding, clarification, and structuring.

Requires NO API keys. Used whenever external LLM providers are unavailable,
unconfigured, or experiencing timeouts/rate limits.
"""

from datetime import datetime
import re
import time
from typing import Any

from app.services.doubt.base import (
    ConceptExplanation,
    DoubtAnalysis,
    LLMProvider,
)

# Domain keyword dictionaries for deterministic mapping
SUBJECT_TOPIC_MAP: dict[str, dict[str, list[str]]] = {
    "Computer Science": {
        "Recursion": ["recursion", "recursive", "base case", "call stack", "factorial", "fibonacci"],
        "Data Structures": ["array", "linked list", "stack", "queue", "binary tree", "tree", "graph", "hash map", "hash table"],
        "Algorithms": ["binary search", "sorting", "merge sort", "quick sort", "time complexity", "big o", "dynamic programming"],
        "Programming Basics": ["variable", "loop", "for loop", "while loop", "if else", "function", "pointer", "syntax error"],
        "Databases": ["sql", "database", "query", "select", "join", "primary key", "foreign key", "table", "schema"],
        "Web Development": ["html", "css", "javascript", "react", "api", "rest api", "http", "fetch", "endpoint"],
        "Object Oriented Programming": ["class", "object", "inheritance", "polymorphism", "encapsulation", "constructor", "method"],
    },
    "Mathematics": {
        "Calculus": ["calculus", "derivative", "derivatives", "differentiation", "integral", "integrals", "integration", "limit", "limits", "chain rule", "continuity"],
        "Linear Algebra": ["matrix", "matrices", "determinant", "eigenvalue", "vector", "dot product"],
        "Algebra": ["quadratic", "polynomial", "equation", "factorization", "roots"],
        "Probability & Statistics": ["probability", "variance", "standard deviation", "mean", "median", "normal distribution", "bayes"],
        "Trigonometry": ["sin", "cos", "tan", "trigonometry", "radian", "hypotenuse", "identity"],
    },
    "Physics": {
        "Mechanics": ["velocity", "acceleration", "force", "newton", "gravity", "momentum", "friction", "inertia", "kinetic"],
        "Thermodynamics": ["thermodynamics", "entropy", "heat", "temperature", "carnot", "ideal gas"],
        "Electromagnetism": ["electric current", "voltage", "resistance", "ohm", "magnetic field", "circuit", "capacitor"],
        "Optics": ["reflection", "refraction", "lens", "focal length", "prism", "diffraction"],
    },
    "Chemistry": {
        "Organic Chemistry": ["organic", "alkane", "alkene", "benzene", "functional group", "isomerism"],
        "Inorganic Chemistry": ["periodic table", "transition metal", "coordination", "bonding", "ionic", "covalent"],
        "Physical Chemistry": ["equilibrium", "kinetics", "rate of reaction", "mole concept", "stoichiometry", "ph scale", "acid", "base"],
    },
    "Biology": {
        "Cell Biology": ["cell", "mitosis", "meiosis", "membrane", "mitochondria", "nucleus"],
        "Genetics": ["dna", "rna", "gene", "mutation", "chromosome", "allele", "inheritance"],
        "Physiology": ["photosynthesis", "respiration", "enzyme", "circulation", "digestion", "nervous system"],
    },
}

TELUGU_SCRIPT_RE = re.compile(r"[\u0c00-\u0c7f]")
TELUGU_ROMAN_KEYWORDS = {
    "lo", "ki", "ante", "enti", "ela", "enduku", "cheyali", "artham",
    "kaledu", "unna", "ledu", "chesanu", "ravadam", "cheptara", "doubt",
    "oka", "kani", "ani", "mari", "edi", "eppudu",
}

GENERIC_AMBIGUOUS_PHRASES = {
    "help", "help me", "not working", "code not working", "i have a doubt",
    "doubt", "please explain", "what to do", "confused", "stuck",
    "idk", "dont understand", "don't understand", "getting error", "got error",
    "syntax error", "not getting output", "wrong output",
}


def detect_language(text: str) -> str:
    """Detect whether input is Telugu, Telugu-English code-mixed, or English."""
    cleaned = text.strip()
    if not cleaned:
        return "en"

    has_telugu_script = bool(TELUGU_SCRIPT_RE.search(cleaned))
    words = set(re.findall(r"\b[a-zA-Z]+\b", cleaned.lower()))
    has_roman_telugu = bool(words & TELUGU_ROMAN_KEYWORDS)

    if has_telugu_script and words:
        return "te-en"
    if has_telugu_script:
        return "te"
    if has_roman_telugu:
        return "te-en"
    return "en"


def identify_domain(text: str) -> tuple[str | None, str | None, str | None]:
    """Identify subject, topic, and subtopic by keyword matching."""
    text_lower = text.lower()
    for subject, topics in SUBJECT_TOPIC_MAP.items():
        for topic, keywords in topics.items():
            for kw in keywords:
                if re.search(r"\b" + re.escape(kw) + r"s?\b", text_lower):
                    # Check for subtopic match if keyword is a specific detail
                    subtopic = kw.capitalize() if kw.lower() != topic.lower() else None
                    return subject, topic, subtopic
    return None, None, None


class DeterministicFallbackProvider(LLMProvider):
    """Deterministic, rule-based fallback provider.

    Always available, never fails due to network, and preserves student intent.
    """

    @property
    def name(self) -> str:
        return "deterministic_fallback"

    def is_configured(self) -> bool:
        return True  # Always configured

    async def analyze_doubt(
        self,
        text: str,
        language_hint: str = "auto",
        context_history: list[dict[str, str]] | None = None,
    ) -> DoubtAnalysis:
        started = time.perf_counter()
        cleaned_text = (text or "").strip()
        warnings: list[str] = [
            "Running with deterministic local fallback (no external AI key required)."
        ]

        if not cleaned_text:
            return DoubtAnalysis(
                original_text="",
                detected_language="en",
                subject=None,
                topic=None,
                subtopic=None,
                context=None,
                student_intent="Empty question submitted.",
                missing_information=["Student doubt text is empty."],
                confidence_score=0.0,
                needs_clarification=True,
                clarification_question="It looks like no doubt was recorded. Could you please state your question or describe what you're working on?",
                structured_title="Unspecified Doubt",
                structured_question="Student submitted an empty doubt query.",
                ai_enhanced=False,
                provider=self.name,
                latency_ms=0,
                warnings=warnings,
            )

        lang = detect_language(cleaned_text) if language_hint in ("auto", "") else language_hint
        subject, topic, subtopic = identify_domain(cleaned_text)

        text_lower = cleaned_text.lower()
        word_count = len(cleaned_text.split())
        is_substantive = word_count >= 7 and "?" in cleaned_text and topic is not None
        is_short = word_count <= 4 or len(cleaned_text) < 18
        is_generic = any(re.search(r"\b" + re.escape(phrase) + r"\b", text_lower) for phrase in GENERIC_AMBIGUOUS_PHRASES)

        needs_clarification = False
        clarification_question: str | None = None
        suggested_options: list[str] = []
        missing_info: list[str] = []

        if not is_substantive and (is_generic or is_short):
            needs_clarification = True
            missing_info.append("Specific topic or problem statement is missing.")
            if "code" in text_lower or "program" in text_lower or "error" in text_lower or "syntax" in text_lower:
                clarification_question = "Which programming language are you using, and what error or unexpected behavior are you seeing?"
                suggested_options = ["Python", "Java", "C++", "JavaScript", "SQL"]
                missing_info.append("Programming language and error details.")
            elif lang in ("te", "te-en"):
                clarification_question = "Mee doubt e subject/topic gurincho konchem detail ga cheptara? (Could you share more details about your subject or topic?)"
                suggested_options = ["Computer Science", "Mathematics", "Physics", "General"]
            else:
                clarification_question = "Could you tell me which subject or specific topic you are studying, and what part feels confusing?"
                suggested_options = ["Computer Science", "Mathematics", "Physics", "Other"]
        elif not subject:
            # Topic not recognized but has some text
            missing_info.append("Subject and topic could not be automatically identified.")
            if "?" in cleaned_text or word_count >= 6:
                needs_clarification = False
            else:
                needs_clarification = True
                clarification_question = "What subject or concept does this question relate to?"
                suggested_options = ["Computer Science", "Mathematics", "Physics", "Chemistry"]

        # Formulate teacher-ready title & question
        if topic:
            structured_title = f"Query on {topic}: {subtopic or 'Concept clarification'}"
        elif subject:
            structured_title = f"{subject} Doubt"
        else:
            structured_title = "Classroom Doubt"

        # Preserve student's exact meaning in the teacher-ready question
        if lang in ("te", "te-en"):
            structured_question = (
                f"Student Doubt (Original):\n\"{cleaned_text}\"\n\n"
                f"Core Question:\nThe student is asking for clarification regarding {topic or 'the current concept'}. "
                f"Please review the student's question and explain the concept and resolution."
            )
        else:
            first_sentence = cleaned_text.rstrip(".").rstrip("?")
            if not first_sentence.endswith("?"):
                first_sentence += "?"
            structured_question = (
                f"Student Question:\n{first_sentence}\n\n"
                f"Context & Clarification:\nThe student is seeking conceptual clarity on {topic or subject or 'this topic'}."
            )

        context_notes = f"Original language: {lang}. Domain: {subject or 'General'} -> {topic or 'Unspecified'}."
        confidence = 0.5 if needs_clarification else (0.85 if topic else 0.7)
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        return DoubtAnalysis(
            original_text=cleaned_text,
            detected_language=lang,
            subject=subject,
            topic=topic,
            subtopic=subtopic,
            context=f"Subject: {subject or 'General'}, Topic: {topic or 'General'}",
            student_intent=f"Student needs clarity on: {cleaned_text[:120]}",
            missing_information=missing_info,
            confidence_score=confidence,
            needs_clarification=needs_clarification,
            clarification_question=clarification_question,
            suggested_clarification_options=suggested_options,
            structured_title=structured_title,
            structured_question=structured_question,
            context_notes=context_notes,
            ai_enhanced=False,
            provider=self.name,
            latency_ms=elapsed_ms,
            warnings=warnings,
        )

    async def clarify_doubt(
        self,
        original_text: str,
        clarification_question: str,
        student_answer: str,
        previous_analysis: dict[str, Any] | None = None,
    ) -> DoubtAnalysis:
        started = time.perf_counter()
        combined_text = f"{original_text.strip()} [Clarification: {student_answer.strip()}]"

        # Re-run analysis on the combined text
        updated = await self.analyze_doubt(combined_text)
        updated.original_text = original_text  # Keep original pristine
        # Once student provides an answer, clear the clarification gate
        updated.needs_clarification = False
        updated.clarification_question = None
        updated.confidence_score = min(1.0, updated.confidence_score + 0.2)

        # Enhance structured question with the student's clarification
        updated.structured_question = (
            f"Original Doubt:\n\"{original_text}\"\n\n"
            f"Additional Student Context:\n\"{student_answer}\"\n\n"
            f"Structured Question for Teacher:\n"
            f"The student is asking about {updated.topic or updated.subject or 'the topic'}. "
            f"Specifically: {student_answer.strip()}."
        )
        updated.context_notes = f"Student answered: '{student_answer}'. Context updated."
        updated.latency_ms = int((time.perf_counter() - started) * 1000)
        return updated

    async def explain_concept(
        self,
        topic: str,
        context: str | None = None,
        language: str = "en",
    ) -> ConceptExplanation:
        started = time.perf_counter()
        clean_topic = topic.strip() or "General Concept"

        # Build helpful deterministic educational scaffold
        explanation = (
            f"Here is a quick overview of {clean_topic}:\n\n"
            f"1. Core Idea: {clean_topic} is an essential concept in this subject.\n"
            f"2. How it works: Break the problem down into smaller, manageable parts.\n"
            f"3. Common Pitfall: Make sure you clearly identify the boundary conditions or base requirements.\n"
            f"4. Next step: Once you check the teacher's response, verify with an example problem."
        )
        key_points = [
            f"Understand the main definition of {clean_topic}.",
            "Identify the inputs, operations, and expected outputs.",
            "Watch out for edge cases and termination conditions.",
        ]
        example = f"Consider a simple case where {clean_topic} is applied step by step."
        analogy = f"Think of {clean_topic} like climbing a staircase: each step builds upon the one before it."

        if language in ("te", "te-en"):
            explanation = (
                f"{clean_topic} gurinchi simple ga:\n\n"
                f"1. Core Idea: {clean_topic} anedi ee topic lo oka mukhyamaina concept.\n"
                f"2. How it works: Pedda problem ni chinna parts ga divide chesi solve cheyadam.\n"
                f"3. Note: Base condition or rule ni sarigga check cheyandi."
            )
            key_points = [
                f"{clean_topic} basic definition ni artham chesukondi.",
                "Step-by-step ga execute cheyandi.",
                "Boundary conditions marchipokandi.",
            ]

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return ConceptExplanation(
            topic=clean_topic,
            explanation=explanation,
            key_points=key_points,
            example=example,
            analogy=analogy,
            provider=self.name,
            latency_ms=elapsed_ms,
        )
