# Sodhnus AI

AI-driven document chat app (FastAPI + React). Upload a document and chat with it using RAG, with source citations.

## What's included (MVP scaffold)

- FastAPI backend with JWT cookie auth + Google OAuth endpoints
- Document upload, storage, DB records, and background ingestion worker (Celery)
- Extraction + chunking for PDF/DOCX/PPTX/XLSX/CSV (+ image/video placeholders)
- Embeddings + Qdrant vector search + streaming chat responses (SSE)
- React + Vite + Tailwind futuristic UI (login + workspace)

## Project structure

- `backend/` — FastAPI app, ingestion, RAG, workers
- `frontend/` — React UI
- `docker-compose.yml` — api, worker, postgres, redis, qdrant (minio optional)
- `create-project.md` — full product/architecture plan

## Quick start (local dev)

### 1) Prereqs
- Python 3.11+
- Node.js 18+
- Docker (recommended for Postgres/Redis/Qdrant)

### 2) Configure env
```bash
cp .env.example .env
```
Set at least `JWT_SECRET`, `SESSION_SECRET`. For real answers/embeddings set `OPENAI_API_KEY`.
For Google sign-in, set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI`.

### 3) Start infra (DB/Redis/Qdrant)
```bash
docker compose up -d postgres redis qdrant
```

### 4) Run backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 5) Run worker (separate terminal)
```bash
cd backend
# activate the same venv
celery -A app.workers.tasks worker --loglevel=info --pool=solo
```
> On Windows, `--pool=solo` is often required. For a no-Redis dev fallback you can set `INGEST_MODE=inline` (ingests in-process).

### 6) Run frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Notes

- Tables are auto-created on API startup for MVP convenience. Use Alembic for real migrations.
- Image/video ingestion are safe placeholders until OCR/Whisper/vision are configured.
- If `OPENAI_API_KEY` is not set, the app still runs but answers/semantic embeddings are fallback-quality.
- Google OAuth uses backend redirect flow (`/api/auth/google/login` -> callback) and httpOnly cookies.

## Key endpoints

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/google/login`
- `POST /api/documents` (upload), `GET /api/documents`
- `POST /api/chats`, `POST /api/chats/{chat_id}/messages` (SSE stream)

## Next steps

- Add Alembic migrations and proper job status events (SSE)
- Add OCR (Tesseract/PaddleOCR) and Whisper transcription
- Add hybrid retrieval + reranker
- Harden security (rate limits, file scanning, strict CORS/origins)
