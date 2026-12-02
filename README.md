# CareerPilot AI

**AI-Powered Internship & Job Discovery, Resume Matching & Application Automation Platform**

CareerPilot AI is a full-stack personal AI career assistant built with **React + TypeScript + Tailwind CSS + TanStack Query + Recharts** on the frontend and **Python + FastAPI + SQLAlchemy + Alembic + PostgreSQL + Celery + Redis** on the backend.

## Core Capabilities

1. **Authentication & User Data Isolation**: JWT access + refresh tokens, bcrypt password hashing, forgot/reset password, per-user isolated resumes/profiles/applications, and account deletion.
2. **Resume Management & AI Parsing**: Upload PDF/DOCX resumes (`PyMuPDF`, `python-docx`), extract structured candidate data without inventing facts, and verify/edit your candidate profile.
3. **Modular Job Discovery Engine**: Connectors for public APIs (`RemotiveSource`, `ArbeitnowSource`) plus a clearly labeled `DemoJobSource` (`DEMO_MODE=true`) with SHA-256 deduplication and expiration detection.
4. **Hybrid AI + Deterministic Resume Matching Engine**: Configurable weights (Required Skills 35%, Preferred 15%, Education/Eligibility 20%, Projects/Experience 20%, Location/Preferences 10%) with separate `ELIGIBLE` / `INELIGIBLE` enforcement.
5. **AI Resume Tailoring Studio**: Side-by-side `Original Resume | Tailored Resume` diff viewer, accept/reject modifications, inline editing, and ATS-friendly PDF (`fpdf2`) & DOCX (`python-docx`) downloads.
6. **Application Tracking & Controlled Auto-Apply**: 11-stage Kanban board with drag-and-drop, verified application answer preparation (flagging sensitive/legal questions for manual input), Playwright automation runner with CAPTCHA/terms guards, global **PAUSE AUTO-APPLY** and **STOP ALL AUTOMATIONS** controls.
7. **Email Classification, Interview Prep & Analytics**: Gmail OAuth integration (encrypted token storage via Fernet), email status classification, AI follow-up/thank-you drafting (never auto-sent), STAR-method interview prep grounded in verified projects, and Recharts analytics.

---

## Quick Start (Local Development)

### 1. Environment Setup
Copy `.env.example` to `.env` and configure your AI provider (`AI_PROVIDER=openai`, `gemini`, or `local_fallback` for deterministic offline mode):

```bash
cp .env.example .env
```

### 2. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs are available at `http://localhost:8000/docs`.

### 3. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## Running with Docker Compose (PostgreSQL + Redis + Celery)

```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API & Swagger Docs: `http://localhost:8000/docs`

### Database Migrations (Alembic)
```bash
cd backend
alembic revision --autogenerate -m "initial schema"
alembic upgrade head
```

---

## Deploying to Render (Backend) + Vercel (Frontend)

### 1. Backend on Render
1. Push your repository to GitHub (make sure `backend/.env` is **not** committed — it is in `.gitignore`).
2. In Render, click **New + → Blueprint** (uses `render.yaml`) or create a **Web Service** manually:
   - **Root Directory**: `backend`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
3. Create a **Render PostgreSQL** database and set `DATABASE_URL` in your Render Web Service environment variables.
4. Set `SECRET_KEY` (random string), `DEMO_MODE=false`, `AI_PROVIDER=local_fallback` (or `gemini`/`openai` with your API key), and `BACKEND_CORS_ORIGINS=["https://<your-vercel-domain>.vercel.app"]`.

### 2. Frontend on Vercel
1. In Vercel, click **Add New → Project** and import your GitHub repository.
2. Set **Root Directory** to `frontend` (Framework Preset: **Vite**).
3. Add Environment Variable:
   - `VITE_API_URL` = `https://<your-render-service>.onrender.com` (no trailing slash).
4. Deploy. `frontend/vercel.json` handles React Router SPA rewrites automatically.

---

## Testing

```bash
cd backend
pytest tests -v
```
```bash
cd frontend
npm run build
```

## ATS Resume Checker

Navigate to **ATS Resume Checker** (`/ats-checker`) to upload a text-based PDF or DOCX resume, paste a job description or pick a discovered job from CareerPilot AI, and receive:
- **Estimated ATS Compatibility Score** (0–100) using configurable weights (`ATS_WEIGHT_SKILLS`, `ATS_WEIGHT_KEYWORDS`, `ATS_WEIGHT_EXPERIENCE`, `ATS_WEIGHT_EDUCATION`, `ATS_WEIGHT_STRUCTURE`, `ATS_WEIGHT_FORMATTING` in `.env`)
- **Keyword Analysis** (Matched, Missing Important, and Suggested if genuine)
- **Formatting & Structure Diagnostics** plus truthful **AI / Rule-Based Recommendations**
- **Improve My Resume** side-by-side comparison with PDF/DOCX export and user-scoped analysis history (full resume text is never persisted)
