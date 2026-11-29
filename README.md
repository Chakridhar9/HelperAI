# HelperAI — Voice-first Classroom Doubt Assistant

**Ask without fear. Learn without limits.**

HelperAI removes communication barriers between students and teachers by transforming spoken classroom doubts into clear, structured, teacher-ready questions—while preserving the student's original meaning and keeping students and teachers in control.

## Current Build Stage
- **Stage 0:** Completed & approved with security/evidence guardrails.
- **Stage 1 (Foundation):** FastAPI modular monolith, SQLite/Alembic foundation, strict audio upload validation, React + Vite + Tailwind design system, keyless health check, Docker Compose configuration.

## Quick Start (Local, Zero API Keys Required)

### 1. Backend
```bash
cd backend
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Docker Compose (One-Command Startup)
```bash
cp .env.example .env
docker compose up --build
```
- Frontend: `http://localhost:5173` (configurable via `FRONTEND_PORT`)
- Backend API & Docs: `http://localhost:8000/docs` (configurable via `APP_PORT`)

## Architecture & Documentation
- [Decision Log](docs/decision-log.md)
- [Risk Register](docs/risk-register.md)
- [Environment Example](.env.example)
