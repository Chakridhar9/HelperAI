# HelperAI STT Benchmark Guide

## Purpose

This benchmark system measures **real, empirical** speech-to-text accuracy, latency, and reliability
for HelperAI's priority use cases: English, Telugu, Telugu-English code-mixing, and Indian accents.

> **No results are pre-populated here.** All numbers in this document require actual benchmark runs
> with real audio files and real API keys. Stage 4 declares STT capability as *provisional and
> unverified* until this benchmark is completed.

---

## Prerequisites

1. **API keys** — set at least one in `backend/.env`:
   ```
   SARVAM_API_KEY=your-sarvam-key-here
   GROQ_API_KEY=your-groq-key-here
   ```

2. **Audio samples** — record or source WAV files (16kHz, mono, PCM) for each case below and
   place them in `benchmark/audio_samples/`. See recording specifications.

3. **Python** — same environment as the backend (Python 3.11+, with `httpx` and `pydantic`
   installed via `backend/requirements.txt`).

---

## Recording Specifications

| Field | Requirement |
|---|---|
| Format | WAV (PCM, 16-bit) |
| Sample rate | 16000 Hz (Sarvam and Groq Whisper accept higher, 16k recommended) |
| Channels | Mono |
| Duration | 2–60 seconds |
| Environment | Quiet room (baseline), then repeat with background noise for noise cases |

---

## Required Audio Files

Place in `benchmark/audio_samples/`:

| File | Language | Expected transcript | Category |
|---|---|---|---|
| `en_01_simple_question.wav` | en-IN | I don't understand how recursion works in binary trees | english |
| `en_02_tech_terms.wav` | en-IN | What is the difference between a stack and a queue in data structures | english |
| `en_03_indian_accent.wav` | en-IN | Sir I am not able to understand the normalization concept in databases | accent |
| `te_01_simple.wav` | te-IN | recursion అంటే ఏమిటి | telugu |
| `te_02_doubt.wav` | te-IN | binary tree లో insertion ఎలా జరుగుతుంది | telugu |
| `mix_01_te_en.wav` | auto | recursion concept clear గా అర్థం కావడం లేదు sir | code_mix |
| `mix_02_te_en.wav` | auto | pointer and reference లో difference చెప్పగలరా | code_mix |
| `en_04_hesitation.wav` | en-IN | um I wanted to ask about how uh linked lists work | hesitation |
| `en_05_background_noise.wav` | en-IN | can you explain the merge sort algorithm | noise |
| `en_06_short.wav` | en-IN | what is a pointer | english |

---

## Running the Benchmark

```bash
# From HelperAI root directory:
cd backend

# Sarvam benchmark
python ../benchmark/run_benchmark.py --provider sarvam --audio-dir ../benchmark/audio_samples

# Groq Whisper benchmark
python ../benchmark/run_benchmark.py --provider groq --audio-dir ../benchmark/audio_samples
```

Results are written to `benchmark/results/<provider>_<timestamp>.json`.

---

## Metrics Measured

| Metric | Description |
|---|---|
| **WER** | Word Error Rate (lower is better; 0.0 = perfect, 1.0 = no matches) |
| **Latency** | End-to-end wall-clock time from HTTP request to JSON response (ms) |
| **Success rate** | Percentage of cases where transcription was returned without an error |
| **Confidence** | Provider-reported confidence (0–1) or Whisper avg_logprob-derived estimate |
| **Failure rate** | Cases returning HTTP 4xx/5xx, timeout, or malformed response |

---

## Interpreting Results

- **WER < 0.15** — Acceptable for HelperAI's use case (student reviews + edits).
- **WER 0.15–0.35** — Usable but confidence warning shown to student; editing encouraged.
- **WER > 0.35** — Low confidence — student is prompted to re-record or type.
- **Missing files** — Cases are marked `SKIP` with no data fabricated.

---

## Current Status (Stage 4)

| Provider | English WER | Telugu WER | Code-Mix WER | Avg Latency | Status |
|---|---|---|---|---|---|
| Sarvam | *NOT RUN* | *NOT RUN* | *NOT RUN* | *NOT RUN* | **UNVERIFIED** |
| Groq Whisper | *NOT RUN* | *NOT RUN* | *NOT RUN* | *NOT RUN* | **UNVERIFIED** |

> Results above will be updated after real benchmark runs with real audio files and real API keys.
> No numbers have been fabricated or estimated. This table must not be cited as evidence of
> real performance until `benchmark/results/*.json` files exist.

---

## Cost Estimates (per benchmark run, 10 audio files ~2–10 seconds each)

| Provider | Approximate cost |
|---|---|
| Sarvam AI | Check current pricing at [sarvam.ai](https://sarvam.ai) |
| Groq Whisper | Check current pricing at [groq.com](https://groq.com) — Whisper is currently free on the free tier |

---

## Fallback Behavior (implemented regardless of benchmark results)

The STT adapter chain is:
1. **Sarvam** (primary — if `SARVAM_API_KEY` configured)
2. **Groq Whisper** (secondary fallback — if `GROQ_API_KEY` configured)
3. **HTTP 503** returned to client with message directing user to text fallback

The student is **always** shown the transcript for review and editing before proceeding.
Low confidence or empty transcripts trigger a visible warning and re-record prompt.
