# CampusAid

An intelligent university information retrieval and student service management system (capstone project).

CampusAid lets students ask questions about university regulations in natural language and get answers grounded in approved documents, with verifiable citations. It also lets them submit and track course-registration inquiries and transcript requests. Staff and administrators manage requests, documents, and users.

> **Status:** Phase 1 (project foundation) complete. See [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) for progress.

## Documents

- [Architecture plan](docs/ARCHITECTURE.md): system design, data model, security, RAG pipeline, evaluation
- [Implementation plan](IMPLEMENTATION_PLAN.md): phased checklist, decisions log, test results

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router) · React 19 · TypeScript · Tailwind CSS 4 · shadcn/ui |
| Backend | Python 3.12 · FastAPI · Pydantic · SQLAlchemy 2 · Alembic |
| Database | PostgreSQL 16 + pgvector |
| Tooling | uv · pnpm · ruff · mypy · pytest · ESLint · Prettier · Vitest · Docker Compose |

## Repository Layout

```
backend/    FastAPI app (app/), migrations (alembic/), tests (tests/)
frontend/   Next.js app (src/), proxies /api/v1 to the backend
docs/       Architecture and (later) evaluation and security reports
```

## Prerequisites

- Docker with Docker Compose v2
- For local development without Docker: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 22 with [pnpm](https://pnpm.io/)

## Quick Start (Docker)

```bash
cp .env.example .env
```

Set `SECRET_KEY` in `.env` to a long random value:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Build and start everything:

```bash
docker compose up -d --build
```

- Frontend: http://localhost:3000
- API health: http://localhost:3000/api/v1/health (proxied) or http://localhost:8000/api/v1/health
- API docs (OpenAPI): http://localhost:8000/api/docs

The backend applies database migrations automatically on start.

## Local Development (without Docker for the apps)

Start only the database:

```bash
docker compose up -d db
```

Backend (in `backend/`). `.env` is read from the current directory, so copy it in or export the variables:

```bash
cd backend && cp ../.env .env && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --reload
```

Frontend (in `frontend/`):

```bash
cd frontend && pnpm install && pnpm dev
```

## Environment Configuration

All configuration is through environment variables; see [.env.example](.env.example). Secrets are never committed, and nothing secret uses the `NEXT_PUBLIC_` prefix.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signing key (min 32 chars) |
| `DATABASE_URL` | SQLAlchemy URL for PostgreSQL (`postgresql+psycopg://…`) |
| `CORS_ORIGINS` | Comma-separated allowed origins |
| `EXPOSE_DOCS` | Serve OpenAPI docs at `/api/docs` |
| `BACKEND_URL` | Backend address for the Next.js proxy (needed at build time) |
| `NEXT_PUBLIC_API_URL` | API base path used by the browser (default `/api/v1`) |
| `LLM_*`, `OPENAI_API_KEY`, `EMBEDDING_*` | AI provider settings (used from Phase 4) |
| `STORAGE_PROVIDER`, `STORAGE_PATH` | Document storage (used from Phase 4) |

## Database Migrations

```bash
cd backend
uv run alembic upgrade head          # apply
uv run alembic downgrade -1          # roll back one
uv run alembic revision --autogenerate -m "describe change"
```

## Testing

Backend tests use a dedicated, disposable PostgreSQL database on port 5433:

```bash
docker compose --profile test up -d db-test
```

```bash
cd backend && uv run pytest
```

Lint, format check, and type-check:

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app
```

Frontend unit tests, lint, types, and formatting:

```bash
cd frontend && pnpm test && pnpm lint && pnpm typecheck && pnpm format:check
```
