# HelperAI — Architecture Decision Log

All major technical decisions, rationale, alternatives, costs, risks, and validation methods are tracked here.

## D1 — Modular Monolith (FastAPI + React/Vite/TypeScript/Tailwind)
- **Status:** Accepted (Stage 0)
- **Decision:** Single FastAPI backend modular monolith + React SPA frontend communicating via REST (`/api/v1/*`) and authenticated WebSockets (`/api/v1/ws`).
- **Reason:** Avoids distributed state bugs across the doubt lifecycle (`Draft -> Submitted -> Pending Teacher -> Answered -> Follow-up -> Resolved`) and enables fast, reliable Docker deployment.
- **Alternatives Considered:** Microservices, Next.js fullstack, Flask.
- **Cost:** $0 tooling overhead.
- **Risks:** Two build targets (`backend/`, `frontend/`).
- **Validation Method:** Stage 1 local + Docker Compose startup and `/api/v1/health` integration check.

## D2 — SQLite Local Default + PostgreSQL Deployment Support
- **Status:** Accepted with Stage 0 Correction #3
- **Decision:** Start with SQLite (`sqlite:///./helperai.db`) for zero-config local development via SQLAlchemy 2.0 + Alembic (`render_as_batch=True`), supporting `DATABASE_URL` swap to PostgreSQL for Docker/deployment without dual-database code paths.
- **Reason:** Guarantees immediate reliable local development even without a running database server, while preserving clean Alembic migrations for PostgreSQL.
- **Alternatives Considered:** Postgres-only local dev, MongoDB.
- **Cost:** $0.
- **Risks:** Dialect differences between SQLite and PostgreSQL.
- **Validation Method:** Run Alembic migrations and `pytest` against SQLite locally and PostgreSQL in Docker Compose.

## D3 — Production-Strict Security & Secret Isolation
- **Status:** Accepted with Stage 0 Corrections #4 & #5
- **Decision:** `APP_ENV=production` strictly requires `JWT_SECRET_KEY` (>= 32 chars, non-default) at startup and hard-disables all development verification links or demo shortcuts. Ephemeral dev secrets are isolated to `development`/`test`.
- **Reason:** Eliminates risk of shipping insecure defaults or auth bypasses to production.
- **Validation Method:** Automated `pytest` startup validation tests for `production` vs `development`.

## D4 — Provisional STT & LLM Providers Pending Empirical Benchmarks
- **Status:** Provisional (Pending Stage 4 & Stage 5 Benchmarks)
- **Decision:** Design clean adapter interfaces for STT (`Sarvam -> Groq -> Manual/Text fallback`) and LLM (`Gemini -> Groq -> Deterministic Heuristic fallback`). **No language accuracy (especially Telugu / Telugu-English code-mixing) or clustering capability is claimed until benchmarked.**
- **Validation Method:** Stage 4 recorded audio benchmark (WER, meaning preservation, latency) & Stage 5 20-case LLM evaluation suite.

## D5 — Strict Audio Validation & Deletion by Default
- **Status:** Accepted with Stage 0 Corrections #7 & #8
- **Decision:** Validate uploaded audio for size, duration, MIME type, and file magic bytes/header integrity. Process audio transiently and delete immediately after transcription; disclose external AI processing and minimize PII sent to external providers.
- **Validation Method:** Stage 1 unit tests for malformed/spoofed uploads + Stage 4 voice pipeline integration tests.

## D6 — Provisional TF-IDF Insights Clustering
- **Status:** Provisional (Pending Stage 9 Evaluation)
- **Decision:** Start classroom doubt grouping with local `scikit-learn` TF-IDF on real submitted records; evaluate multilingual (Telugu + English) grouping quality before advertising multilingual clustering.
- **Validation Method:** Stage 9 clustering evaluation on realistic multi-doubt datasets.

## D7 — Stage 3 Authentication, RBAC & Classroom Isolation
- **Status:** Accepted & Verified (Stage 3)
- **Decision:** Password hashing via `bcrypt`, stateless HS256 JWT tokens (`sub` + `role` + `exp`), server-side role enforcement (`require_student` / `require_teacher`), and server-side classroom membership checks on both REST (`/api/v1/classrooms/*`) and WebSocket (`/api/v1/ws/classrooms/{id}`) endpoints. Demo logins (`is_demo=True`, `is_verified=True`) are gated behind `demo_mode_enabled`.
- **Reason:** Prevents client-side role spoofing, cross-classroom data leakage, and unauthenticated WebSocket access.
- **Validation Method:** `pytest` suite (`test_stage3_auth_classrooms.py`) covering registration, login, expired/malformed JWTs, demo mode disablement, cross-teacher/cross-student RBAC isolation, and WebSocket handshake rejection/acceptance.
