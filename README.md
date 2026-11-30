# HelperAI — Voice-first Classroom Doubt Assistant

**Ask without fear. Learn without limits.**

HelperAI bridges the communication gap in classrooms by transforming spoken doubts into clear, structured, teacher-ready questions—while preserving student meaning, protecting privacy, and keeping both student and teacher in control of the learning loop.

---

## 🌟 Key Features

1. **Voice-First Input & Text Fallback:** Web Audio API recording with real-time waveform visualization, silence detection (1800ms), and instant fallback to manual typing.
2. **AI Doubt Structuring & Clarification:** Automatically structures spoken doubts into teacher-ready titles, questions, subjects, and topics. Students review and confirm all text before sending.
3. **Student Privacy & Anonymity:** Students can submit doubts anonymously with a single toggle. The server automatically masks student names, emails, and identifiers across dashboards, notifications, and WebSocket streams.
4. **Teacher Queue & Triage:** Teachers receive doubts in real-time, inspect original transcripts and English translations side-by-side, and approve responses (AI suggestions are never dispatched automatically).
5. **Closed-Loop Resolution Lifecycle:** Multi-turn follow-up discussions ("I Still Have a Doubt"), explicit understanding confirmation ("I Understood"), and thread reopening.
6. **Real-Time Updates & Notifications:** Native WebSockets with automatic 5-second polling fallback, plus persistent database-backed notification history with mark-as-read and direct thread links.

---

## 🏗️ Architecture & Technology Stack

- **Backend:** FastAPI (Python 3.11), SQLAlchemy 2.0 ORM, Alembic migrations, Uvicorn, PyJWT, WebSockets.
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Lucide icons.
- **Databases Supported:**
  - **SQLite:** Zero-config default for quick local developer runs.
  - **PostgreSQL:** Production-grade persistence via Docker Compose (`postgres:16-alpine`).
- **Reverse Proxy / Serving:** Nginx 1.27 Alpine (in Docker), Vite Dev Proxy (in local development).

---

## 🚀 Quick Start for Hackathon Judges & Developers

HelperAI is fully **keyless by default**. You do **not** need external speech-to-text (Sarvam/Groq) or LLM (Gemini) API keys to run, demo, or evaluate the complete end-to-end workflow.

### Option A: Docker Compose (Recommended)

Requires Docker Desktop or Docker Engine running:

```bash
# 1. Clone the repository (or navigate to your local checkout)
git clone <repository-url>
cd HelperAI

# 2. (Optional) Create environment file from template
cp .env.example .env

# 3. Build and launch all services (PostgreSQL + Backend + Frontend/Nginx)
docker compose up --build -d
```

- **Frontend Application:** Open [http://localhost:5173](http://localhost:5173) in your browser.
- **Backend API & Swagger Docs:** Open [http://localhost:8000/docs](http://localhost:8000/docs)
- **API Health Check:** Open [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)

To view logs:
```bash
docker compose logs -f
```

To stop:
```bash
docker compose down
```

---

### Option B: Local Clean Installation (Without Docker)

#### Prerequisites:
- Python 3.11+
- Node.js 20+ & npm

#### 1. Backend Setup:
```bash
cd backend

# Create and activate virtual environment (optional but recommended)
python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On Linux/macOS:
# source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run migrations (initializes local helperai.db SQLite database)
python -m alembic upgrade head

# Start FastAPI server
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

#### 2. Frontend Setup:
Open a new terminal window:
```bash
cd frontend

# Install dependencies
npm install

# Start Vite development server
npm run dev
```
Open [http://localhost:5173](http://localhost:5173) in your browser.

---

## 🎯 3-Minute Demo Guide for Judges

HelperAI includes one-click demo logins pre-configured with sample classrooms:

1. **Open Two Browser Windows:**
   - **Window 1 (Student):** Navigate to [http://localhost:5173](http://localhost:5173) and click **"Demo Student"**.
   - **Window 2 (Teacher):** Open an incognito window, navigate to [http://localhost:5173](http://localhost:5173), and click **"Demo Teacher"**.

2. **Student Asks a Doubt (Window 1):**
   - Click **"Ask a Doubt"**.
   - Click the microphone to record speech, or switch to **"Text Fallback"** and enter:
     > *"I don't understand how recursion reaches the base case in quicksort."*
   - Notice the AI Structuring card: intent, title, and topic tags are generated deterministically without requiring external API keys.
   - Check **"Submit anonymously to teacher"**.
   - Check **"I have reviewed this question..."** and click **"Confirm & Ready for Teacher"**.

3. **Teacher Triages and Answers (Window 2):**
   - Without refreshing Window 2, observe the new doubt appearing live in the **Doubt Queue** with an unread notification badge.
   - Note the author is masked as `"Anonymous Student"`.
   - Select the doubt, draft an explanation in the composer, and click **"Approve & Send Reply"**.
   - Status updates to `Answered`.

4. **Closed-Loop Resolution (Windows 1 & 2):**
   - In Window 1 (Student), the notification bell rings and the doubt shows the teacher's answer.
   - Student clicks **"I Still Have a Doubt"** and types: *"What if the array has only 1 element?"*
   - Status transitions back to `Follow-up` (Open). Teacher in Window 2 responds.
   - Student clicks **"I Understood (Mark Resolved)"**.
   - Doubt transitions to `Resolved`, remaining searchable and reopenable in the history.

---

## ⚙️ Environment Variables & Optional Providers

All settings are configured in `.env` (copy from `.env.example`). Key variables include:

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | Environment mode (`development`, `test`, `production`) |
| `APP_PORT` | `8000` | Backend API port |
| `FRONTEND_PORT` | `5173` | Frontend port |
| `DATABASE_URL` | `sqlite:///./helperai.db` | Database connection string (PostgreSQL in Docker Compose) |
| `DEMO_MODE_ENABLED` | `true` | Enables 1-click Demo Student & Teacher accounts |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Allowed CORS origins for the API |

### Optional External AI Providers (Fallbacks Active When Unset)
- **Speech-to-Text:** `SARVAM_API_KEY`, `GROQ_API_KEY`, `DEEPGRAM_API_KEY`, `OPENAI_API_KEY`.
  *Fallback:* When unconfigured, the application offers clean Text Fallback and deterministic transcription simulation.
- **LLM Structuring:** `GEMINI_API_KEY`, `GROQ_API_KEY`.
  *Fallback:* When unconfigured, the system uses rule-based NLP heuristics to extract intent, titles, and curriculum topics without throwing runtime errors.

---

## 🧪 Verification & Test Commands

Run the comprehensive test suites locally:

```bash
# Backend pytest suite (104 tests)
cd backend
python -m pytest

# Stage 8 resolution lifecycle tests specifically
python -m pytest tests/test_stage8_resolution.py -v

# Frontend TypeScript compilation & typecheck
cd ../frontend
npm run typecheck

# Frontend production build
npm run build
```

---

## 🔍 Troubleshooting & Known Limitations

1. **Port Conflicts:** If port `8000` or `5173` is already in use, modify `APP_PORT` or `FRONTEND_PORT` in your `.env` file.
2. **Microphone Permissions:** Browser security requires `localhost` or `https://` for Web Audio recording. If permission is denied in browser settings, the application automatically presents the Text Fallback mode.
3. **Docker on Windows Sandbox:** The Docker Engine named pipe (`npipe:////./pipe/docker_engine`) requires standard host permissions.
