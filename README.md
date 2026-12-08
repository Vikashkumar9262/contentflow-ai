# ContentFlow AI

An enterprise-style content operations portfolio MVP: a custom FastAPI CMS and React publishing dashboard for editorial teams. Import existing material, sanitize it, apply a brand template, review and publish, and track content health.

## Quick start (Windows PowerShell)

Prerequisites: Python 3.12, Node.js 22, Git. Docker Desktop is optional. Start from the extracted `contentflow-ai` directory.

Terminal 1 — API (SQLite, no Docker required):

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If activation is blocked, run `Set-ExecutionPolicy -Scope Process RemoteSigned` in that terminal. If you prefer not to activate, invoke `.\.venv\Scripts\python.exe` directly. Use a fresh terminal for the frontend.

Terminal 2 — from repository root:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open http://localhost:5173. Local accounts: `admin / local-demo-password`, `editor / local-editor-password`, `reviewer / local-reviewer-password`. These credentials are for local development ONLY. The API Swagger docs are at http://127.0.0.1:8000/docs; health at `/health`. Tokens expire after eight hours. Sign out and back in after expiry.

## Demo walkthrough

1. Sign in as admin. Import `samples/content.csv` from the Import screen (three drafts).
2. Open the Privacy test page and verify the example email and fake password are redacted.
3. Create a page with an announcement template, description, tags, and HTML content. Insert blocks with Heading, Paragraph, List and Link buttons.
4. Save draft → Submit for review → Approve → Publish. Open the resulting public link. To demonstrate separation of duties, submit as editor, approve as reviewer, and publish as admin. Reopening a published page unpublishes it in this MVP.
5. Upload a PNG/JPEG in Assets, set width/quality/alt text, and download the optimized WebP. Insert an asset in a draft with the image selector. Its optimized image becomes public only while referenced by a published, unexpired page. Verify the image contains no sensitive data.
6. Run Quality scan. The sample's internal editorial-guide link is flagged until that target is published. Set a past expiry date on a draft to see an expired finding. Duplicate detection is normalized exact-text matching.
7. Test AI & redaction. Without a model, summarization and tags use an explicitly labeled extractive fallback. Rewriting requires a configured model.
8. Use bulk metadata on selected drafts/rejected pages. Review audit history. Changes to approved/published pages require reopening first.

## PostgreSQL with Docker Compose

From the repo root (stop the standalone API first):

```powershell
Copy-Item backend/.env.example backend/.env -ErrorAction Stop
# Skip the copy if you already created and edited this file.
docker compose up -d --build
docker compose ps
docker compose logs -f backend
```

The Compose file overrides `DATABASE_URL` to connect the API to PostgreSQL 16. It uses a development-only database password and named volume. Keep the frontend running separately with `npm run dev`. SQLite and Postgres do not share data automatically. `docker compose down` retains data; `docker compose down -v` deletes the development database volume.

## Genuine GenAI (optional)

Install Ollama on the Windows host, then `ollama pull llama3.2`. In `backend/.env`, set:

```dotenv
AI_BASE_URL=http://localhost:11434/v1
AI_MODEL=llama3.2
AI_API_KEY=
```

Restart the standalone API. For Docker Desktop use `http://host.docker.internal:11434/v1` instead, and configure Ollama networking appropriately (do not expose Ollama publicly). For cloud hosting, use a reachable OpenAI-compatible LLM provider endpoint including `/v1` if required, its actual model identifier, and API key. Do not use localhost on Render to reach your PC. AI input is redacted with limited regex rules before sending; do not send confidential material without an approved provider and human verification. Review generated output; it never publishes automatically.

## Architecture

```mermaid
flowchart LR
    U[Editorial dashboard / React] -->|HTTPS + bearer token| A[FastAPI custom CMS]
    A --> D[(PostgreSQL or local SQLite)]
    A --> I[Import parsers + HTML sanitizer + regex redaction]
    A --> P[Pillow image optimization]
    P --> S[(Optional S3-compatible storage)]
    A --> L[Optional OpenAI-compatible LLM]
    A --> Q[Quality and expiry scan]
    R[Public reader] -->|GET /p/slug| A
```

### Feature matrix

| Feature | Implementation |
|---|---|
| Publishing | Three reusable brand templates, HTML block editor, public HTML page with metadata |
| Content lifecycle | Draft → review → approved → published, reject/reopen/archive/restore and audit events |
| Access | Three fixed role accounts from environment variables, signed short-lived bearer tokens |
| Migration | CSV, HTML, TXT, text-based PDF, DOCX; up to 12 MB per file, 200 CSV rows |
| Privacy | HTML allowlist and regex-based email, phone, ID/card candidates and labeled secret redaction |
| Assets | Pillow resize, WebP, metadata stripping via re-encoding; database or optional S3 storage; explicit published-page image references |
| Metadata | Tags, descriptions, expiration, draft-only bulk edit |
| Quality | Exact duplicate content, expired dates, missing description, internal link checking; external links unverified |
| AI | Optional Ollama/OpenAI-compatible chat API; non-generative fallback for summary/tagging |
| Search | Keyword search, not embedding/semantic search |
| Testing | Pytest integration tests; Playwright and axe test definitions; GitHub Actions pipeline |
| Deployment | Docker Compose, Render blueprint, Vercel Vite config |

## Tests

```powershell
# In backend, activated virtual environment
python -m pytest -q
# In frontend, with local backend running on port 8000 using demo credentials
npm run build
npx playwright install chromium
npm run test:e2e
```

Backend tests ran successfully in the delivery environment. Frontend build/browser tests and live cloud/Docker/PostgreSQL/LLM/S3 integrations were not executed there. Run these commands locally and fix any environment-specific issues before advertising deployment.

## GitHub

Create an empty GitHub repository called `contentflow-ai` (do not initialize README or gitignore). In the project root:

```powershell
git init
git add .
git status
git diff --cached --stat
git commit -m "Initial release: ContentFlow AI publishing platform"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/contentflow-ai.git
git push -u origin main
```

Verify no `.env`, local DB, `.venv` or `node_modules` is staged. CI runs on push. Commit the npm-generated `package-lock.json` after installing dependencies, and optionally switch CI to `npm ci`.

## Deploy Render API + Vercel frontend

### 1. Render database
Create a PostgreSQL database in Render (or another supported PostgreSQL provider). Check current plan limits, expiry, network and cost. Copy the internal database URL when the database is in the same Render region. Never commit it. Production must not rely on a SQLite file on Render's ephemeral filesystem. By default, images are stored in the database for persistence; for larger workloads configure S3.

### 2. Render backend
Use New → Web Service, connect the repository, choose Docker runtime and `backend` as Root Directory (Dockerfile inside it). Alternatively use the root `render.yaml` blueprint and supply the prompted variables. Set:

| Variable | Value |
|---|---|
| APP_ENV | production |
| APP_SECRET | random secret, at least 32 characters |
| ADMIN_PASSWORD | unique strong password, at least 12 characters |
| EDITOR_PASSWORD | optional unique strong password |
| REVIEWER_PASSWORD | optional unique strong password |
| DATABASE_URL | PostgreSQL connection URL |
| CORS_ORIGINS | your exact Vercel origin (initially can set a placeholder, update after frontend deploy) |
| AI_BASE_URL, AI_MODEL, AI_API_KEY | optional cloud provider values |

Generate a random secret locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Docker command binds to `$PORT` automatically. Set health check path `/health`. Wait for deployment to complete, then visit `https://YOUR-API.onrender.com/health` and `/docs`.

### 3. Vercel frontend
Import the same GitHub repository into Vercel. Choose root directory `frontend`, framework Vite, install command `npm install`, build `npm run build`, output `dist`. Set `VITE_API_URL=https://YOUR-API.onrender.com` (no trailing `/api`). Deploy. Copy the actual HTTPS frontend origin and set it as Render `CORS_ORIGINS` (comma-separated for multiple known domains, no trailing slash). Redeploy the affected service. Vite env values are embedded in client bundles; never put a password/key in `VITE_*`.

Official references: https://render.com/docs/docker ; https://render.com/docs/disks ; https://vercel.com/docs/frameworks/frontend/vite .

### Optional S3 storage
Create a private bucket and grant a least-privilege credential access to its `contentflow/` prefix. Configure `S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION` and, for MinIO/other compatible services, `S3_ENDPOINT_URL`. The API streams downloads behind auth. Do not switch a populated deployment's storage configuration without migrating existing assets.

## API map

| Method | Path | Purpose |
|---|---|---|
| GET | /health | DB health |
| POST | /api/login | Authentication |
| GET | /api/dashboard | Counts |
| GET | /api/templates | Brand templates |
| GET, POST | /api/pages | List/search and create |
| PUT | /api/pages/{id} | Edit draft |
| POST | /api/pages/{id}/transition | Workflow transition |
| GET | /api/pages/{id}/audit | Review history |
| POST | /api/bulk-metadata | Update selected drafts |
| POST | /api/import | File import |
| POST | /api/sanitize | Redact and sanitize |
| GET, POST | /api/assets | Library / optimization |
| GET | /api/assets/{id}/download | Private optimized asset |
| POST | /api/ai | AI assistance |
| GET | /api/quality | Quality report |
| GET | /p/{slug} | Published non-expired HTML |
| GET | /media/{id} | Image referenced by published non-expired page |

## Scope and production gaps

This is a functioning portfolio MVP, not an enterprise-certified CMS. Intentionally not implemented: Strapi, Tailwind, OpenCV, Presidio/NER, LangChain, FAISS/pgvector, Celery/Redis, SharePoint integration, visual drag-and-drop builder, external HTTP broken-link checks (SSRF-safe design required), scheduled quality scans and near-duplicate semantic search. Imports and image processing are synchronous with size limits; scanned PDF OCR and original layout preservation are not supported. Animated images become a static WebP. Pattern redaction can miss split text, names, addresses, images, or obfuscated PII and can falsely flag other numbers. It is not a security/compliance guarantee. Avoid real sensitive data in demos. Before enterprise use: individual identities/SSO, hashed user passwords, token revocation, rate limiting, tenant isolation, safe resource limits, malware scanning, migrations (Alembic), concurrency/version controls, durable audit logging, backups, storage lifecycle, LLM evaluation and accessibility audit. `create_all` is for MVP setup only. No cloud resources are automatically created by this archive.
