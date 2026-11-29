# HelperAI — Risk Register

| ID | Risk | Severity | Status | Mitigation & Verification |
| :--- | :--- | :--- | :--- | :--- |
| **R1** | Docker Desktop daemon unavailable inside sandbox (`Access is denied`) | High | Active — **Docker UNVERIFIED** | Verify `docker compose up --build` explicitly outside sandbox with Docker Desktop running before claiming Docker support. |
| **R2** | No external STT/LLM API keys configured initially | High | Mitigated | Keyless startup, `/api/v1/health` provider visibility, Demo mode, and deterministic/text fallbacks built from Stage 1. |
| **R3** | Telugu & Telugu-English code-mixed STT accuracy unknown | High | Open (Stage 4) | Benchmark Sarvam, Groq Whisper, and fallback paths with recorded corpus; require editable transcript review before AI/submission. |
| **R4** | `ffmpeg` missing on Windows host | Medium | Active | Capture standard browser formats (`webm`/`wav`); validate content headers; add `ffmpeg` inside backend Docker image if transcoding is needed. |
| **R5** | AI hallucinating missing metadata or auto-answering | High | Open (Stage 5/7) | Strict `null`-allowed JSON schema, student confirmation gate, explicit teacher "Approve & Send" requirement. |
| **R6** | Malformed or spoofed audio uploads | Medium | Mitigated in Stage 1 | Server-side MIME, size, and magic-byte header validation (`audio_validation.py`). |
| **R7** | Dev auth shortcuts leaking into production | Critical | Mitigated in Stage 1 | Startup config raises `ValueError` if production lacks strong `JWT_SECRET_KEY`; dev verification links disabled when `APP_ENV=production`. |
| **R8** | Unauthenticated or cross-classroom WebSocket access | High | Planned (Stage 3/7) | Authenticate WS handshake via JWT token and authorize classroom membership server-side on connect. |
| **R9** | TF-IDF clustering fails across Telugu + English mixed doubts | Medium | Open (Stage 9) | Mark clustering provisional; normalize/cluster on English-translated structured questions or benchmark multilingual embeddings in Stage 9. |
| **R10** | Fake success states or fabricated analytics | Critical | Policy Locked | Return honest HTTP error codes (`4xx`/`5xx`); derive all insights strictly from persisted DB records. |
