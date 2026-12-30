# Sodhnus AI

> **Sodhnus AI** is an AI-driven chat application: upload a document (PDF, DOCX, PPTX, XLSX, image, video) and instantly chat with it. FastAPI backend, React frontend, futuristic UI.

---

## 1. Overview

Users upload a file, the system processes it in the background, and within seconds the user can ask questions and get answers grounded in that document, with citations (page number, slide number, sheet/cell range, or video timestamp).

### Key clarification: "training on the go"

Do **not** fine-tune a model per document. It is slow, expensive, and unnecessary. Use **RAG (Retrieval-Augmented Generation)**:

1. Extract text/content from the file
2. Split it into chunks
3. Convert chunks into embeddings
4. Store them in a vector database
5. On each question, retrieve the most relevant chunks and pass them to an LLM

This gives the "trained on the go" experience, ready in seconds to a few minutes, with no training cost.

---

## 2. Features

### MVP
- **Sign in with Google** (OAuth 2.0 / OpenID Connect), plus optional email/password
- Drag-and-drop upload with live processing progress
- Support for PDF, DOCX, PPTX, XLSX/CSV, images, and videos
- Chat with streaming responses
- Source citations that link back to the exact page/slide/timestamp
- Multiple documents per user, with the ability to chat with one or many
- Chat history

### Later
- Multi-user workspaces and team sharing
- More sign-in providers (GitHub, Microsoft, Apple)
- Document summary on upload and auto-suggested questions
- Voice input and voice output
- Export chat as PDF/Markdown
- Cross-document comparison
- Share a document chat via link

---

## 3. Architecture

```
┌────────────┐      ┌──────────────────────┐      ┌─────────────────┐
│  React UI  │ ───► │   FastAPI (REST+SSE) │ ───► │ Object Storage  │
│  (Vite)    │ ◄─── │                      │      │ (S3 / MinIO)    │
└────────────┘      └─────────┬────────────┘      └─────────────────┘
                              │
                    enqueue ingestion job
                              │
                    ┌─────────▼──────────┐
                    │ Redis + Worker     │  (Celery / ARQ)
                    │  - parse           │
                    │  - chunk           │
                    │  - embed           │
                    └─────────┬──────────┘
                              │
              ┌───────────────┼────────────────┐
              ▼               ▼                ▼
        PostgreSQL      Vector DB          LLM / Embedding
        (metadata,      (Qdrant or         provider
         chats)         pgvector)          (API or local)
```

### Request flow

**Upload**
1. Client uploads file to `POST /api/documents`
2. API saves file to storage, creates a DB row with status `queued`, enqueues a job
3. Worker parses, chunks, embeds, and stores vectors, updating status along the way
4. Client receives progress via SSE or WebSocket and unlocks the chat when status is `ready`

**Ask**
1. Client sends question to `POST /api/chat/{document_id}`
2. Backend embeds the question, retrieves top-k chunks (hybrid search + rerank)
3. Backend builds a prompt with the chunks and chat history, then streams the LLM answer back via SSE
4. Response includes citations

---

## 4. Tech Stack

| Layer | Choice | Notes |
|---|---|---|
| Frontend | React + Vite + TypeScript | |
| Styling | Tailwind CSS | |
| Animation | Framer Motion | |
| 3D / effects | Three.js / React Three Fiber (optional), tsParticles | |
| State / data | Zustand, TanStack Query | |
| Backend | FastAPI (Python 3.11+) | async, Pydantic v2 |
| Task queue | Celery or ARQ + Redis | background ingestion |
| Database | PostgreSQL | |
| Auth | Google OAuth 2.0 / OIDC (Authlib) + JWT in httpOnly cookies | email/password as fallback |
| Vector store | Qdrant (or pgvector to keep it simple) | |
| File storage | MinIO / S3 (local disk for dev) | |
| Embeddings | OpenAI `text-embedding-3-small`, or local `bge-m3` / `e5` | |
| LLM | Claude / GPT / local Llama via Ollama | provider-agnostic wrapper |
| Reranker (optional) | `bge-reranker` / Cohere Rerank | big quality boost |

---

## 5. Ingestion Pipeline by File Type

| Type | Extraction approach | Citation unit |
|---|---|---|
| **PDF** | `PyMuPDF` / `pdfplumber`; OCR fallback (`Tesseract` / `PaddleOCR`) for scanned pages; table extraction | page number |
| **DOCX** | `python-docx` or `docx2python`; preserve headings and tables | heading / section |
| **PPTX** | `python-pptx`; slide text, notes, tables; render slide images and run vision/OCR for charts | slide number |
| **XLSX / CSV** | `pandas` / `openpyxl`; convert each sheet to row-group chunks with headers repeated; for numeric questions, also enable a **text-to-pandas** tool | sheet + cell range |
| **Image** | OCR for text plus a **vision LLM** caption/description; store both | image |
| **Video** | `ffmpeg` extracts audio, then **Whisper** / `faster-whisper` for timestamped transcript; optional keyframe sampling plus vision captions | timestamp |

### Chunking rules
- Target 300 to 800 tokens per chunk with 10 to 15% overlap
- Split on structure first (headings, paragraphs, slides, rows), then by size
- Attach metadata to every chunk: `document_id`, `page/slide/sheet`, `timestamp`, `section_title`, `chunk_index`
- Keep tables intact where possible

### Processing status stages
`queued → uploading → parsing → chunking → embedding → ready` (or `failed` with an error message)

---

## 6. Retrieval and Answering

1. **Query rewriting**: condense chat history plus the new question into a standalone query
2. **Hybrid search**: vector similarity + keyword (BM25) search, merged
3. **Rerank**: take the top 20 and keep the best 5 to 8
4. **Prompt**: system instructions + retrieved chunks (with source tags) + history + question
5. **Answer rules** (in the system prompt):
   - Answer only from the provided context
   - If the answer isn't in the document, say so
   - Cite sources as `[1]`, `[2]` mapped to page/slide/timestamp
6. **Stream** tokens to the UI via SSE

For small documents (fits in the model context), you can skip retrieval and send the entire document. It is simpler and often more accurate.

---

## 7. API Design

```
POST   /api/auth/register             # email/password (optional)
POST   /api/auth/login                # email/password (optional)
GET    /api/auth/google/login         # redirects to Google consent screen
GET    /api/auth/google/callback      # handles Google redirect, sets session cookies
POST   /api/auth/refresh              # rotate access token
POST   /api/auth/logout               # clear cookies
GET    /api/auth/me                   # current user profile

POST   /api/documents                 # multipart upload
GET    /api/documents                 # list user's documents
GET    /api/documents/{id}            # metadata + status
GET    /api/documents/{id}/events     # SSE: processing progress
GET    /api/documents/{id}/file       # download / preview original
DELETE /api/documents/{id}

POST   /api/chats                     # create chat (one or many document_ids)
GET    /api/chats                     # list chats
GET    /api/chats/{chat_id}/messages
POST   /api/chats/{chat_id}/messages  # ask question → SSE stream
DELETE /api/chats/{chat_id}
```

### SSE message events (chat)
```
event: token       data: {"text": "The report states"}
event: citations   data: [{"id":1,"doc":"abc","page":4,"snippet":"..."}]
event: done        data: {}
```

---

## 8. Database Schema (PostgreSQL)

```sql
users(
  id, email, email_verified, password_hash,   -- password_hash is NULL for Google-only users
  name, avatar_url, created_at, last_login_at
)

oauth_accounts(
  id, user_id, provider,                      -- 'google'
  provider_account_id,                        -- Google's stable `sub` claim
  email, created_at,
  UNIQUE(provider, provider_account_id)
)

documents(
  id, user_id, filename, mime_type, size_bytes,
  storage_path, status, error, page_count,
  summary, created_at
)

chunks(          -- optional mirror of vector payloads
  id, document_id, chunk_index, text,
  page, slide, sheet, start_ts, end_ts, section_title
)

chats(id, user_id, title, created_at)
chat_documents(chat_id, document_id)

messages(
  id, chat_id, role,            -- user | assistant
  content, citations_json, created_at
)
```

Vector DB collection: one collection, with payload filter on `document_id` / `user_id`.

---

## 9. Authentication and Google Sign-In

Sodhnus AI uses a **backend-driven OAuth 2.0 Authorization Code flow with PKCE** (OpenID Connect). The browser never sees the Google client secret, and sessions live in httpOnly cookies.

### 9.1 Google Cloud setup (one time)

1. Go to **Google Cloud Console → APIs & Services** and create a project (for example `sodhnus-ai`)
2. Configure the **OAuth consent screen**: app name `Sodhnus AI`, support email, logo, and scopes `openid`, `email`, `profile`
3. Create credentials: **OAuth client ID → Web application**
4. Add **Authorized JavaScript origins**: `http://localhost:5173` and your production domain
5. Add **Authorized redirect URIs**:
   - `http://localhost:8000/api/auth/google/callback`
   - `https://api.yourdomain.com/api/auth/google/callback`
6. Copy the Client ID and Client Secret into your environment
7. Before launch, switch the consent screen from *Testing* to *In production* so any Google user can sign in

### 9.2 Environment variables (`.env.example`)

```env
GOOGLE_CLIENT_ID=xxxxxxxx.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=change-me
GOOGLE_REDIRECT_URI=http://localhost:8000/api/auth/google/callback
FRONTEND_URL=http://localhost:5173
JWT_SECRET=change-me
SESSION_SECRET=change-me
COOKIE_SECURE=false        # true in production (HTTPS)
```

### 9.3 Login flow

```
React           FastAPI                    Google
  │ click "Continue with Google"             │
  ├──► GET /api/auth/google/login            │
  │         ├── generate state + PKCE ──────►│ consent screen
  │◄────────┴── 302 redirect to Google       │
  │                                          │
  │         ◄── 302 /callback?code&state ────┤
  │         ├── verify state                 │
  │         ├── exchange code for tokens ───►│
  │         │◄── ID token (sub, email, …) ───┤
  │         ├── validate ID token            │
  │         ├── find / link / create user    │
  │         ├── set httpOnly JWT cookies     │
  │◄────────┴── 302 → FRONTEND_URL/app       │
  ├──► GET /api/auth/me  (cookie)            │
  │◄── { id, name, email, avatar_url }       │
```

### 9.4 User matching rules

1. Look up `oauth_accounts` by `(provider='google', provider_account_id=sub)`. If found, log that user in.
2. Else, if a user with the same **verified** email exists, link the Google account to that user (or ask the user to confirm, depending on your policy).
3. Else, create a new user with `email_verified=true`, `password_hash=NULL`, and the name and avatar from Google, then create the `oauth_accounts` row.
4. Reject the login if Google reports `email_verified=false`.

### 9.5 Backend sketch (Authlib)

```python
# app/services/auth.py
from authlib.integrations.starlette_client import OAuth

oauth = OAuth()
oauth.register(
    name="google",
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_id=settings.GOOGLE_CLIENT_ID,
    client_secret=settings.GOOGLE_CLIENT_SECRET,
    client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
)

# app/main.py  (state is stored in a signed session cookie)
app.add_middleware(SessionMiddleware, secret_key=settings.SESSION_SECRET,
                   same_site="lax", https_only=settings.COOKIE_SECURE)

# app/api/auth.py
@router.get("/auth/google/login")
async def google_login(request: Request):
    return await oauth.google.authorize_redirect(request, settings.GOOGLE_REDIRECT_URI)

@router.get("/auth/google/callback")
async def google_callback(request: Request, db=Depends(get_db)):
    token = await oauth.google.authorize_access_token(request)
    info = token["userinfo"]
    if not info.get("email_verified"):
        raise HTTPException(400, "Google email is not verified")
    user = await crud.get_or_create_google_user(
        db, sub=info["sub"], email=info["email"],
        name=info.get("name"), avatar_url=info.get("picture"),
    )
    resp = RedirectResponse(f"{settings.FRONTEND_URL}/app")
    set_auth_cookies(resp, user)          # access + refresh, httpOnly, Secure, SameSite=Lax
    return resp

@router.get("/auth/me")
async def me(user=Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "avatar_url": user.avatar_url}
```

### 9.6 Frontend sketch (React)

```tsx
// components/GoogleSignInButton.tsx
export function GoogleSignInButton() {
  return (
    <a
      href="/api/auth/google/login"
      className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 px-6 py-3
                 backdrop-blur hover:shadow-[0_0_24px_#00E5FF55] transition"
    >
      <GoogleLogo /> Continue with Google
    </a>
  );
}

// ProtectedRoute: call GET /api/auth/me, redirect to /login on 401
```

**Dev tip:** proxy `/api` to `http://localhost:8000` in `vite.config.ts` so the frontend and API share an origin and cookies work without extra CORS setup. If they must be on different origins, enable CORS with `allow_credentials=True`, an explicit origin list, and `credentials: "include"` on fetch.

### 9.7 Notes

- **Logout** clears the cookies and revokes the refresh token server-side
- **Account deletion** removes the user, their `oauth_accounts`, documents, chunks, and vectors
- Use Google's **official button assets and branding rules** on the login screen
- The redirect flow above is the simplest and most secure. Google One Tap (`@react-oauth/google`) is an optional nicer UX that posts an ID token to the backend, which must validate it the same way

---

## 10. Project Structure

```
sodhnus-ai/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/            # config, security, logging
│   │   ├── api/             # routers: auth, documents, chats
│   │   ├── models/          # SQLAlchemy models
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── services/
│   │   │   ├── storage.py
│   │   │   ├── auth.py      # JWT, cookies, Google OAuth, account linking
│   │   │   ├── llm.py       # provider-agnostic wrapper
│   │   │   ├── embeddings.py
│   │   │   ├── vector_store.py
│   │   │   ├── retrieval.py
│   │   │   └── ingestion/
│   │   │       ├── pdf.py
│   │   │       ├── docx.py
│   │   │       ├── pptx.py
│   │   │       ├── excel.py
│   │   │       ├── image.py
│   │   │       ├── video.py
│   │   │       └── chunker.py
│   │   └── workers/         # celery/arq tasks
│   ├── alembic/
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/      # UploadZone, ChatWindow, MessageBubble,
│   │   │                    # CitationChip, DocViewer, Sidebar, ProgressRing,
│   │   │                    # GoogleSignInButton, ProtectedRoute
│   │   ├── pages/
│   │   ├── hooks/           # useSSE, useUpload, useChat
│   │   ├── store/
│   │   ├── lib/api.ts
│   │   └── styles/
│   ├── package.json
│   └── Dockerfile
├── docker-compose.yml       # api, worker, redis, postgres, qdrant, minio
├── .env.example
└── README.md
```

---

## 11. Futuristic UI Design

### Visual language
- **Theme**: dark, deep navy/black base (`#05070F`) with neon cyan (`#00E5FF`), violet (`#8B5CF6`), and magenta (`#FF3DCB`) accents
- **Glassmorphism**: translucent panels, `backdrop-blur`, 1px gradient borders, soft outer glow
- **Typography**: `Space Grotesk` or `Orbitron` for headings, `Inter` for body, `JetBrains Mono` for citations/code
- **Background**: animated gradient mesh or subtle particle field / grid that reacts to the cursor
- **Motion**: Framer Motion spring animations, staggered message entry, glowing pulse on active elements

### Key screens and components
1. **Landing / Upload hero**: a large glowing drop zone with a pulsing ring; file-type icons orbit around it. On drop, the ring becomes a progress arc.
2. **Processing view**: stage tracker (`Parsing → Chunking → Embedding → Ready`) with animated scan-line over a document preview; a "neural network" animation while embedding.
3. **Chat workspace** (3 panes):
   - Left: document library and chat history
   - Center: chat with streaming text, typing shimmer, markdown rendering
   - Right: live document viewer; clicking a citation jumps to the page/slide/timestamp and highlights the snippet
4. **Citation chips**: small glowing pills like `p.4`, `slide 7`, `02:41`
5. **Suggested questions**: floating chips generated from the document summary
6. **Command bar**: `Ctrl+K` to switch documents, start new chat, or search
7. **Voice orb** (optional): animated audio-reactive orb for voice input
8. **Login screen**: a centered glass card over the animated background with a glowing **Continue with Google** button (official Google "G" logo, following Google's branding guidelines), a divider, and an optional email/password form. After sign-in, show the user's avatar and name in the sidebar with a profile menu (sign out).

### UX details
- Optimistic UI and skeleton loaders everywhere
- Drag-and-drop anywhere on the page
- Responsive and mobile friendly (collapsible panes)
- Accessibility: keep contrast ratios, keyboard navigation, and a "reduce motion" toggle

---

## 12. Security and Privacy

- JWT auth (short-lived access token + rotating refresh token), password hashing with Argon2/bcrypt
- Google OAuth hardening: use Authorization Code flow with **PKCE** and a `state` parameter, validate the ID token (signature, `aud`, `iss`, `exp`), and only trust the email when `email_verified` is true
- Store tokens in **httpOnly, Secure, SameSite=Lax** cookies, never in localStorage
- Register exact redirect URIs only in Google Cloud Console; keep the client secret in env/secret manager, never in the frontend
- Request only the `openid email profile` scopes
- Strict per-user isolation, with every query filtered by `user_id`
- File validation: MIME sniffing, extension allowlist, size limits (for example 50 MB docs, 500 MB video)
- Virus scan uploads (ClamAV) in production
- Process files in a sandboxed worker with timeouts
- Guard against **prompt injection** from document content: treat retrieved text as data, not instructions
- Encrypt storage at rest, HTTPS everywhere
- Rate limiting (per user and per IP)
- Let users delete documents, which must remove the file, chunks, and vectors
- Be clear about whether document content is sent to a third-party LLM API

---

## 13. Performance and Scaling

- Always ingest asynchronously; never block the upload request
- Batch embedding calls; cache embeddings by content hash to skip duplicates
- Stream results as soon as text is ready (for example, make the doc chat-ready after the first pages are indexed, then continue in the background)
- Use GPU workers (or an API) for Whisper and OCR on heavy loads
- Horizontal scaling: stateless API containers plus a worker pool
- Cache frequent queries; use connection pooling

---

## 14. Quality and Evaluation

- Build a small test set of documents with question/answer pairs
- Track: retrieval hit rate, answer faithfulness (no hallucination), citation accuracy, latency
- Log user thumbs up/down for continuous improvement
- Tools: Ragas, TruLens, or a custom eval script

---

## 15. Development Roadmap

| Phase | Goal | Deliverables |
|---|---|---|
| **1** (Week 1) | Skeleton | FastAPI + React setup, Docker Compose, upload endpoint, storage, **Google sign-in + JWT sessions** |
| **2** (Week 2) | Text docs | PDF and DOCX ingestion, chunking, embeddings, vector search |
| **3** (Week 3) | Chat | Streaming Q&A with citations, chat history |
| **4** (Week 4) | More formats | PPTX, XLSX, image OCR/vision |
| **5** (Week 5) | Video | Audio transcription, timestamp citations, keyframes |
| **6** (Week 6) | Futuristic UI | Full visual design, animations, document viewer |
| **7** (Week 7) | Hardening | Security audit, rate limits, tests, evals |
| **8** | Launch | Deployment, monitoring (Sentry, Prometheus), docs |

---

## 16. Key Python Dependencies

```txt
fastapi
uvicorn[standard]
pydantic
sqlalchemy
alembic
asyncpg
redis
celery            # or arq
python-multipart
pymupdf
pdfplumber
python-docx
python-pptx
openpyxl
pandas
pytesseract       # or paddleocr
faster-whisper
ffmpeg-python
qdrant-client
sentence-transformers
rank-bm25
tiktoken
anthropic         # and/or openai
python-jose
passlib[argon2]
authlib           # Google OAuth / OIDC client
httpx             # required by Authlib's Starlette client
itsdangerous      # SessionMiddleware (OAuth state)
sse-starlette
```

## 17. Key Frontend Dependencies

```txt
react
react-router-dom
typescript
vite
tailwindcss
framer-motion
zustand
@tanstack/react-query
react-dropzone
react-markdown
react-pdf              # PDF viewer
three / @react-three/fiber   # optional 3D visuals
tsparticles            # optional particle background
lucide-react
@react-oauth/google   # optional: One Tap / popup flow instead of redirect
```

---

## 18. Minimal Code Sketches

### FastAPI upload endpoint
```python
@router.post("/documents", status_code=202)
async def upload_document(file: UploadFile, user=Depends(current_user), db=Depends(get_db)):
    validate_file(file)
    path = await storage.save(file, user.id)
    doc = await crud.create_document(db, user.id, file.filename, path, status="queued")
    ingest_document.delay(str(doc.id))          # background job
    return {"id": doc.id, "status": doc.status}
```

### Streaming chat endpoint
```python
@router.post("/chats/{chat_id}/messages")
async def ask(chat_id: UUID, body: AskIn, user=Depends(current_user)):
    async def event_stream():
        chunks = await retrieval.search(body.question, chat_id, user.id)
        async for token in llm.stream(build_prompt(body.question, chunks)):
            yield {"event": "token", "data": json.dumps({"text": token})}
        yield {"event": "citations", "data": json.dumps(format_citations(chunks))}
        yield {"event": "done", "data": "{}"}
    return EventSourceResponse(event_stream())
```

### React streaming hook
```ts
export async function streamAnswer(chatId: string, question: string, onToken: (t: string) => void) {
  const res = await fetch(`/api/chats/${chatId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ question }),
  });
  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    // parse SSE lines and call onToken(...)
  }
}
```

---

## 19. Open Decisions

- [ ] Hosted LLM API vs. self-hosted open model (cost, privacy, quality)
- [ ] Qdrant vs. pgvector (feature needs vs. fewer moving parts)
- [ ] Per-document chat only, or multi-document workspaces from day one?
- [ ] Max file sizes and retention policy
- [ ] Auth: self-managed Google OAuth + JWT (as specced) vs. managed (Clerk/Auth0/Supabase)
- [ ] Link a Google login to an existing email/password account with the same verified email, or keep them separate?
- [ ] Keep email/password at all, or go Google-only for the MVP?
- [ ] Deployment target: Docker on a VPS, AWS, GCP, or Kubernetes

---

## 20. Success Criteria

- A 50-page PDF becomes chat-ready in under 30 seconds
- First answer token appears in under 2 seconds
- At least 90% of answers include a correct, clickable citation
- All six file types work end to end
- A new user can sign in with Google and reach the upload screen in under 10 seconds
- The UI feels fast, polished, and unmistakably futuristic