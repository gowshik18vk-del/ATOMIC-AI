# ATOMIC AI

A full-stack, Claude-inspired conversational AI platform with a **Multi-Provider Zero-Cost AI Gateway** supporting **OpenRouter**, **Google Gemini Developer API**, **NVIDIA NIM**, **Groq**, and **Cerebras**.

## Key Architecture Highlights

- **Owner-Managed Server-Side Credentials:** Ordinary users never enter or see API keys. All provider keys (`OPENROUTER_API_KEY`, `GEMINI_API_KEY`, `NVIDIA_API_KEY`, `GROQ_API_KEY`, `CEREBRAS_API_KEY`) live strictly in server environment variables.
- **Strict Free Eligibility Engine & Cost Guard:** Every discovered model is evaluated for verified zero-cost inference (`VERIFIED_FREE` vs `PAID` vs `UNKNOWN`). Paid models, unverified pricing, and expiring trial credits are strictly excluded from user-facing catalogues and blocked before inference. Never falls back silently to a paid model.
- **Intelligent Auto Model:** Dynamically chooses the best available verified zero-cost model based on task category, required capabilities (e.g., vision, JSON mode), context window, and provider latency.
- **Provider Routing Engine:** Dedicated adapters (`OpenRouterAdapter`, `GeminiAdapter`, `NVIDIAAdapter`, `GroqAdapter`, `CerebrasAdapter`) using official endpoints, authentication headers, parameter filtering, and normalized SSE streaming.
- **Persistent Workspaces:** SQLite + SQLAlchemy 2 + Alembic migrations for conversations, messages (preserving per-message provider/model attribution when switching models), projects with instructions and files, user preferences, plugins, and usage quotas.
- **Owner-Only Provider Administration:** Protected `/owner/providers` UI and `/api/admin/providers` endpoints gated by `OWNER_ADMIN_TOKEN` (never exposing raw secrets).

---

## Project Structure

```text
ATOMIC AI/
├── .env.example
├── README.md
├── backend/
│   ├── alembic/                 # Alembic migrations
│   ├── app/
│   │   ├── api/routes/          # FastAPI endpoints
│   │   ├── core/                # Settings, structured redacting logs, errors, security
│   │   ├── db/                  # SQLAlchemy 2 models and session management
│   │   ├── providers/           # 5 provider adapters, registry, free eligibility, cost guard, router
│   │   ├── schemas/             # Pydantic v2 schemas
│   │   └── services/            # Chat orchestration, conversations, projects, preferences, plugins
│   └── tests/                   # Pytest unit & integration tests (mocked HTTP transports)
└── frontend/
    └── src/
        ├── components/          # Chat workspace, ModelSelector, Sidebar, Projects, Explore, Plugins, Settings, Owner admin
        ├── hooks/               # TanStack Query + SSE streaming hook with AbortController
        ├── lib/                 # API client & helpers
        ├── store/               # Zustand UI state
        └── tests/               # Vitest component tests
```

---

## Environment Configuration

Copy `.env.example` to `.env` (in the project root or `backend/.env`) and configure any owner-managed provider keys you wish to enable:

```bash
cp .env.example .env
```

Key environment variables:
- `OWNER_ADMIN_TOKEN`: Secret token required in the `X-Owner-Token` header for `/api/admin/*`.
- `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, `NVIDIA_API_KEY`, `GROQ_API_KEY`, `CEREBRAS_API_KEY`: Server-side provider keys (providers left blank are automatically marked unconfigured/unavailable).
- `DAILY_REQUEST_LIMIT`, `MONTHLY_REQUEST_LIMIT`, `DAILY_TOKEN_LIMIT`, `MONTHLY_TOKEN_LIMIT`: Gateway-level usage allowances.
- `GEMINI_BILLING_ENABLED`, `NVIDIA_FREE_TIER_VERIFIED`, `CEREBRAS_FREE_TIER_VERIFIED`: Entitlement verification flags controlling free-tier classification.

### Provider Free-Tier & Data Policy Notes
- **OpenRouter:** Only models reporting `$0` prompt, completion, request, and image pricing are marked `VERIFIED_FREE`. Free upstream routes may log prompts depending on upstream provider settings.
- **Google Gemini Developer API:** Only free-tier models (when `GEMINI_BILLING_ENABLED=false`) in the verified allowlist are permitted. Under the Gemini free tier outside EEA/UK/Switzerland, requests may be used by Google to improve products.
- **NVIDIA NIM:** Non-commercial developer prototyping endpoints; models default to `UNKNOWN` (excluded) unless `NVIDIA_FREE_TIER_VERIFIED=true` and verified.
- **Groq:** Free Developer Tier enforces organization-level RPM/RPD/TPM/TPD limits per model.
- **Cerebras:** Promotional trial credits are not permanent free access; models default to `UNKNOWN` unless `CEREBRAS_FREE_TIER_VERIFIED=true`.

---

## Local Development Setup

### 1. Backend (Python 3.12+ / FastAPI)

```bash
cd backend
uv venv .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"

# Initialize / migrate SQLite database
.venv/Scripts/alembic.exe upgrade head

# Start FastAPI server
.venv/Scripts/uvicorn.exe app.main:app --reload --port 8000
```

### 2. Frontend (React 19 + Vite + TypeScript)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` to use ATOMIC AI. The Vite dev server proxies `/api/*` requests to `http://127.0.0.1:8000`.

Owner administration is available at `http://localhost:5173/owner/providers` (requires `OWNER_ADMIN_TOKEN`).

---

## Automated Testing

### Backend Tests (Pytest)
```bash
cd backend
.venv/Scripts/pytest.exe -v
```

### Frontend Tests & Typecheck / Build
```bash
cd frontend
npm run test
npm run build
```

---

## Deploying to Vercel

This repository is configured for **Vercel Services** via `vercel.json` (plus `backend/pyproject.toml`), deploying two coordinated services behind one domain:

- **`frontend`** (`frontend/`, Vite + React SPA): Serves the UI at `/` with SPA fallback to `index.html`.
- **`backend`** (`backend/`, FastAPI `app.main:app`): Serves all `/api/*` endpoints as Python serverless functions (`maxDuration: 60`s for streaming). Note that `backend/app/` is the Python package inside `backend/`—not a separate service.

1. Open [Vercel](https://vercel.com/new) and import the `gowshik18vk-del/ATOMIC-AI` GitHub repository (leave Root Directory as `./`).
2. Add the following **Server-Side Environment Variables** in Vercel Project Settings:
   - `DATABASE_URL` (recommended: managed PostgreSQL URL such as Neon/Supabase, e.g. `postgresql://...`; if omitted, Vercel falls back to ephemeral `/tmp/atomic_ai.db` SQLite storage)
   - `OWNER_ADMIN_TOKEN` (strong random secret for `/owner/providers`, owner login, and `/api/admin/*`)
   - `AUTH_SECRET` (strong random secret for signing user session tokens)
   - `OWNER_EMAIL` (optional owner email for Google Sign-In auto-elevation)
   - `GOOGLE_CLIENT_ID` (optional Google OAuth client ID for Google Sign-In)
   - `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `NVIDIA_API_KEY`, `GROQ_API_KEY`, `CEREBRAS_API_KEY` (configure any providers you want active)
   - `NVIDIA_FREE_TIER_VERIFIED=true` / `GROQ_FREE_TIER_ENABLED=true` (matching your provider entitlements)
3. Click **Deploy**. All browser requests use same-origin `/api/*` paths routed internally by `vercel.json`.

---

## Production Security Checklist

Before deploying publicly:
1. Terminate **HTTPS/TLS** at a reverse proxy (Caddy, Nginx, Cloudflare, or cloud load balancer).
2. Add end-user **authentication and per-user authorization** (e.g., OAuth/OIDC/JWT) and isolate conversations, projects, and quotas per authenticated user ID.
3. Restrict `CORS_ORIGINS` to your exact production domain(s).
4. Set a high-entropy `OWNER_ADMIN_TOKEN` and store all provider API keys in a server-side secret manager.
5. Migrate `DATABASE_URL` from SQLite to managed PostgreSQL for multi-worker concurrency.
