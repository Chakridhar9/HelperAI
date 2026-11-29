"""HelperAI STT Benchmark Runner

Usage:
    cd backend
    python -m benchmark.run_benchmark --provider sarvam --audio-dir ../benchmark/audio_samples
    python -m benchmark.run_benchmark --provider groq --audio-dir ../benchmark/audio_samples
    python -m benchmark.run_benchmark --all  # run all configured providers

Requirements:
    - API keys configured in backend/.env or environment
    - Audio samples in benchmark/audio_samples/ (see README for recording instructions)
    - Run from: c:\\Users\\hp\\OneDrive\\Desktop\\HelperAI\\backend\\

Output: benchmark/results/<provider>_<timestamp>.json
"""

import argparse
import asyncio
import io
import json
import logging
import os
import sys
import time
import wave
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

# Allow running as a module from backend/
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("helperai.benchmark")

try:
    from app.core.config import Settings
    from app.services.stt import (
        GroqWhisperSTTProvider,
        SarvamSTTProvider,
        STTError,
        STTService,
    )
except ImportError as exc:
    logger.error(
        "Could not import HelperAI modules. Run from the HelperAI root directory: %s", exc
    )
    sys.exit(1)


# ---------------------------------------------------------------------------
# Benchmark case definitions
# ---------------------------------------------------------------------------

@dataclass
class BenchmarkCase:
    """A single benchmark test case with audio file, expected content, and metadata."""
    file: str                     # Relative path under benchmark/audio_samples/
    language: str                  # e.g. "en-IN", "te-IN", "auto"
    expected_text: str             # Ground truth for WER/CER calculation
    category: str                  # "english", "telugu", "code_mix", "accent", "noise", "hesitation"
    description: str               # Human-readable description


@dataclass
class BenchmarkResult:
    """Measured result for one benchmark case."""
    file: str
    category: str
    description: str
    language: str
    provider: str
    transcript: str
    expected_text: str
    detected_language: str
    confidence: float | None
    latency_ms: int
    success: bool
    error: str | None
    warnings: list[str]
    fallback_used: bool
    # Computed metrics (None if expected_text unavailable)
    wer: float | None = None
    meaning_preserved: bool | None = None


BENCHMARK_CASES: list[BenchmarkCase] = [
    # English cases
    BenchmarkCase(
        file="en_01_simple_question.wav",
        language="en-IN",
        expected_text="I don't understand how recursion works in binary trees",
        category="english",
        description="Simple English doubt — recursion in binary trees",
    ),
    BenchmarkCase(
        file="en_02_tech_terms.wav",
        language="en-IN",
        expected_text="What is the difference between a stack and a queue in data structures",
        category="english",
        description="English with technical terminology",
    ),
    BenchmarkCase(
        file="en_03_indian_accent.wav",
        language="en-IN",
        expected_text="Sir I am not able to understand the normalization concept in databases",
        category="accent",
        description="Indian English accent — classroom register",
    ),
    # Telugu cases
    BenchmarkCase(
        file="te_01_simple.wav",
        language="te-IN",
        expected_text="recursion అంటే ఏమిటి",
        category="telugu",
        description="Telugu — what is recursion?",
    ),
    BenchmarkCase(
        file="te_02_doubt.wav",
        language="te-IN",
        expected_text="binary tree లో insertion ఎలా జరుగుతుంది",
        category="telugu",
        description="Telugu — binary tree insertion doubt",
    ),
    # Code-mixed cases (Telugu + English)
    BenchmarkCase(
        file="mix_01_te_en.wav",
        language="auto",
        expected_text="recursion concept clear గా అర్థం కావడం లేదు sir",
        category="code_mix",
        description="Telugu-English code-mix — recursion concept",
    ),
    BenchmarkCase(
        file="mix_02_te_en.wav",
        language="auto",
        expected_text="pointer and reference లో difference చెప్పగలరా",
        category="code_mix",
        description="Telugu-English code-mix — pointers vs references",
    ),
    # Edge cases
    BenchmarkCase(
        file="en_04_hesitation.wav",
        language="en-IN",
        expected_text="um I wanted to ask about how uh linked lists work",
        category="hesitation",
        description="English with hesitations and self-corrections",
    ),
    BenchmarkCase(
        file="en_05_background_noise.wav",
        language="en-IN",
        expected_text="can you explain the merge sort algorithm",
        category="noise",
        description="English with background classroom noise",
    ),
    BenchmarkCase(
        file="en_06_short.wav",
        language="en-IN",
        expected_text="what is a pointer",
        category="english",
        description="Very short English question",
    ),
]


# ---------------------------------------------------------------------------
# Word Error Rate (simple, case-insensitive)
# ---------------------------------------------------------------------------

def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate between reference and hypothesis strings."""
    ref_words = reference.lower().split()
    hyp_words = hypothesis.lower().split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0

    n, m = len(ref_words), len(hyp_words)
    # DP matrix
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if ref_words[i - 1] == hyp_words[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
            else:
                dp[i][j] = 1 + min(dp[i - 1][j], dp[i][j - 1], dp[i - 1][j - 1])
    return round(dp[n][m] / n, 4)


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

async def run_case(
    case: BenchmarkCase,
    provider,
    audio_dir: Path,
) -> BenchmarkResult:
    audio_path = audio_dir / case.file
    if not audio_path.exists():
        return BenchmarkResult(
            file=case.file,
            category=case.category,
            description=case.description,
            language=case.language,
            provider=getattr(provider, "name", "unknown"),
            transcript="",
            expected_text=case.expected_text,
            detected_language="",
            confidence=None,
            latency_ms=0,
            success=False,
            error=f"SKIP — audio file not found: {audio_path}",
            warnings=[],
            fallback_used=False,
            wer=None,
            meaning_preserved=None,
        )

    audio_bytes = audio_path.read_bytes()
    mime = "audio/wav" if case.file.endswith(".wav") else "audio/webm"
    started = time.perf_counter()

    try:
        result = await provider.transcribe(
            audio_bytes=audio_bytes,
            filename=case.file,
            mime_type=mime,
            language_hint=case.language,
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        wer = compute_wer(case.expected_text, result.transcript) if case.expected_text else None
        return BenchmarkResult(
            file=case.file,
            category=case.category,
            description=case.description,
            language=case.language,
            provider=result.provider,
            transcript=result.transcript,
            expected_text=case.expected_text,
            detected_language=result.detected_language,
            confidence=result.confidence,
            latency_ms=latency_ms,
            success=True,
            error=None,
            warnings=result.warnings,
            fallback_used=False,
            wer=wer,
            meaning_preserved=None,
        )
    except STTError as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        return BenchmarkResult(
            file=case.file,
            category=case.category,
            description=case.description,
            language=case.language,
            provider=getattr(exc, "provider", "unknown"),
            transcript="",
            expected_text=case.expected_text,
            detected_language="",
            confidence=None,
            latency_ms=latency_ms,
            success=False,
            error=str(exc),
            warnings=[],
            fallback_used=False,
            wer=None,
            meaning_preserved=None,
        )


def _summarize(results: list[BenchmarkResult]) -> dict:
    successful = [r for r in results if r.success]
    skipped = [r for r in results if r.error and r.error.startswith("SKIP")]
    failed = [r for r in results if not r.success and not (r.error or "").startswith("SKIP")]
    wers = [r.wer for r in successful if r.wer is not None]
    latencies = [r.latency_ms for r in successful]

    by_category: dict[str, dict] = {}
    for r in results:
        cat = r.category
        if cat not in by_category:
            by_category[cat] = {"total": 0, "success": 0, "wers": [], "latencies_ms": []}
        by_category[cat]["total"] += 1
        if r.success:
            by_category[cat]["success"] += 1
            if r.wer is not None:
                by_category[cat]["wers"].append(r.wer)
            by_category[cat]["latencies_ms"].append(r.latency_ms)

    return {
        "total": len(results),
        "successful": len(successful),
        "skipped": len(skipped),
        "failed": len(failed),
        "avg_wer": round(sum(wers) / len(wers), 4) if wers else None,
        "avg_latency_ms": round(sum(latencies) / len(latencies)) if latencies else None,
        "by_category": {
            cat: {
                "success_rate": round(v["success"] / v["total"], 3),
                "avg_wer": round(sum(v["wers"]) / len(v["wers"]), 4) if v["wers"] else None,
                "avg_latency_ms": round(sum(v["latencies_ms"]) / len(v["latencies_ms"])) if v["latencies_ms"] else None,
            }
            for cat, v in by_category.items()
        },
    }


async def run_benchmark(provider_name: str, audio_dir: Path, output_dir: Path) -> None:
    settings = Settings(_env_file="../backend/.env")

    if provider_name == "sarvam":
        provider = SarvamSTTProvider(api_key=settings.sarvam_api_key)
    elif provider_name == "groq":
        provider = GroqWhisperSTTProvider(api_key=settings.groq_api_key)
    else:
        logger.error("Unknown provider: %s. Use 'sarvam' or 'groq'.", provider_name)
        return

    if not provider.is_configured():
        logger.error(
            "Provider '%s' has no API key configured. Set %s_API_KEY in backend/.env",
            provider_name,
            provider_name.upper(),
        )
        return

    logger.info("Running benchmark: provider=%s, cases=%d", provider_name, len(BENCHMARK_CASES))
    results: list[BenchmarkResult] = []
    for case in BENCHMARK_CASES:
        logger.info("  [%s] %s", case.category, case.description)
        result = await run_case(case, provider, audio_dir)
        if result.success:
            logger.info(
                "    ✓ WER=%.3f confidence=%s latency=%dms",
                result.wer or 0,
                result.confidence,
                result.latency_ms,
            )
        else:
            logger.warning("    ✗ %s", result.error)
        results.append(result)

    summary = _summarize(results)

    output_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_file = output_dir / f"{provider_name}_{ts}.json"
    out_file.write_text(
        json.dumps(
            {
                "benchmark_run": {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "provider": provider_name,
                    "audio_dir": str(audio_dir),
                    "IMPORTANT": "These are real empirical results obtained by running audio through the actual provider API.",
                },
                "summary": summary,
                "results": [asdict(r) for r in results],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    logger.info("Results written to %s", out_file)
    logger.info("Summary: %s", json.dumps(summary, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="HelperAI STT Benchmark Runner")
    parser.add_argument("--provider", choices=["sarvam", "groq"], help="STT provider to benchmark")
    parser.add_argument(
        "--audio-dir",
        type=Path,
        default=Path("../benchmark/audio_samples"),
        help="Directory containing benchmark .wav audio files",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("../benchmark/results"),
        help="Directory to write benchmark results JSON",
    )
    args = parser.parse_args()

    if not args.provider:
        parser.print_help()
        sys.exit(1)

    asyncio.run(run_benchmark(args.provider, args.audio_dir, args.output_dir))


if __name__ == "__main__":
    main()
