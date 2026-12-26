# CampusAid

An intelligent university information retrieval and student service management system (capstone project).

CampusAid lets students ask questions about university regulations in natural language and get answers grounded in approved documents, with verifiable citations. It also lets them submit and track course-registration inquiries and transcript requests. Staff and administrators manage requests, documents, and users.

> **Status:** complete and usable end to end, except that the assistant's answers have not been evaluated with a real AI model yet ([how to do it](docs/EVALUATION_REPORT.md#measuring-the-real-assistant)). Progress and decisions are in the [implementation plan](IMPLEMENTATION_PLAN.md).
>
> All included documents and demo data are fictional. Nothing here is the policy of a real university.

## Features

- **AI assistant** that answers only from approved university documents, shows the exact source passage, handles follow-up questions, reports contradictions, and refuses when the documents have no answer.
- **Documents:** upload PDF or text files, review the extracted text, approve, replace with a new version, withdraw.
- **Course-registration inquiries and transcript requests** with attachments, replies, status history, and notifications.
- **Staff workspace:** shared department list, assignment, internal notes, links to official documents.
- **Administration:** accounts and roles, departments, activity log, settings.
- **Security:** permissions enforced on the server for every endpoint, tested automatically for every role.

## Documents

- [Architecture](docs/ARCHITECTURE.md): design, diagrams, data model, workflows, deployment, and known limitations
- [Evaluation report](docs/EVALUATION_REPORT.md): how the assistant is measured, and the results
- [Acceptance checklist](docs/ACCEPTANCE.md): every PRD criterion with its test
- [Security report](docs/SECURITY_REPORT.md): tests, findings, and accepted risks
- [Implementation plan](IMPLEMENTATION_PLAN.md): phased checklist, decisions log, test results

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router) · React 19 · TypeScript · Tailwind CSS 4 · shadcn/ui |
| Backend | Python 3.12 · FastAPI · Pydantic · SQLAlchemy 2 · Alembic |
| Database | PostgreSQL 16 + pgvector |
| Tooling | uv · pnpm · ruff · mypy · pytest · ESLint · Prettier · Vitest · Playwright · Docker Compose · GitHub Actions |

## Repository Layout

```
backend/    FastAPI app (app/), migrations (alembic/), tests (tests/)
frontend/   Next.js app (src/); in `pnpm dev` it proxies /api/v1 to the backend
gateway/    The single entry point: nginx (development) and Caddy (production)
scripts/    End-to-end test runner
docs/       Architecture, evaluation, and security reports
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

- App: http://localhost:3000 (an nginx gateway routes `/api/` to the backend and everything else to the frontend)
- API health: http://localhost:3000/api/v1/health
- API docs (OpenAPI): http://localhost:8000/api/docs

The backend applies database migrations automatically on start.

### Add demo data

Creates fictional accounts, documents, and requests, and prints how to sign in. It needs working [AI providers](#ai-providers), and it refuses to run in production:

```bash
docker compose exec backend python -m seed.demo
```

### Create the first administrator

Not needed if you added the demo data.

Students register themselves, but administrators can't. Create the first one from the CLI; it prompts for the password, so the password never lands in shell history:

```bash
docker compose exec backend python -m app.cli create-admin --email admin@example.edu --name "Ada Admin"
```

Further staff and administrator accounts are then created under **Users and staff**.

### Password-reset emails in development

With `EMAIL_BACKEND=console` (the default, and refused in production), reset emails are written to the backend log instead of being sent:

```bash
docker compose logs backend | grep -A8 "Email (console backend)"
```

### AI providers

The assistant and the document `worker` need a language model and an embedding model:

- **Real:** set `OPENAI_API_KEY` in `.env`. Any OpenAI-compatible service works through `LLM_BASE_URL`, `LLM_MODEL`, and the `EMBEDDING_*` settings.
- **Offline (development only):** set `LLM_PROVIDER=fake` and `RAG_SIMILARITY_THRESHOLD=0.2`. It quotes the best-matching sentence by shared words and doesn't understand meaning.

After switching embedding providers, reprocess existing documents; until then the assistant can't find them.

### Try it

1. Sign in as an administrator, add a department, and upload a document under **Manage documents**. Fictional samples are in [backend/seed/documents](backend/seed/documents).
2. When it has been processed, check the extracted text and approve it.
3. Register a student account in another browser and ask the **AI assistant** about it, or submit a request.
4. Create a staff account under **Users and staff** to handle the request.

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

## Production Deployment

You need a server with Docker, a domain name pointing at it, and ports 80 and 443 open. HTTPS certificates are obtained automatically.

1. Create `.env` from `.env.example` and set `DOMAIN`, a new `SECRET_KEY`, a new `POSTGRES_PASSWORD`, `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, and the `SMTP_*` settings.
2. Start it:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   ```

3. Create the first administrator:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend python -m app.cli create-admin --email you@your-university.edu --name "Your Name"
   ```

It refuses to start with unsafe settings, such as the example secret key. To update, get the new code and repeat step 2; database migrations run automatically.

**Files:** kept in a Docker volume. For S3-compatible storage, set `STORAGE_PROVIDER=s3`, the `S3_*` settings, and `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`.

**Backups:** back up the database and the files together, for example every night. This saves the database:

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > campusaid.dump
```

## Environment Configuration

All configuration is through environment variables; see [.env.example](.env.example). Secrets are never committed, and nothing secret uses the `NEXT_PUBLIC_` prefix.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signing key (min 32 chars) |
| `DATABASE_URL` | SQLAlchemy URL for PostgreSQL (`postgresql+psycopg://…`) |
| `CORS_ORIGINS` | Comma-separated allowed origins |
| `EXPOSE_DOCS` | Serve OpenAPI docs at `/api/docs` (default: on, except in production) |
| `FRONTEND_URL` | Public app URL, used in password-reset links |
| `ACCESS_TOKEN_TTL_MINUTES`, `REFRESH_TOKEN_TTL_DAYS`, `PASSWORD_RESET_TTL_MINUTES` | Session and reset-link lifetimes |
| `COOKIE_SECURE` | Secure cookies (HTTPS only); defaults to on in production |
| `RATE_LIMIT_*` | Per-minute limits for login, registration, and password recovery |
| `EMAIL_BACKEND`, `EMAIL_FROM`, `SMTP_*` | Outgoing email (`console` for development, `smtp` otherwise) |
| `BACKEND_URL` | Backend address for the Next.js dev proxy (needed at build time) |
| `NEXT_PUBLIC_API_URL` | API base path used by the browser (default `/api/v1`) |
| `LLM_*`, `OPENAI_API_KEY`, `EMBEDDING_*` | AI provider settings |
| `RATE_LIMIT_REQUESTS_PER_MINUTE`, `MAX_ATTACHMENT_MB` | Limits for inquiries and transcript requests |
| `RAG_*`, `RATE_LIMIT_AI_PER_MINUTE` | Answering limits and evidence threshold |
| `CHUNK_*`, `MAX_UPLOAD_MB`, `MAX_PDF_PAGES` | Document processing limits |
| `STORAGE_PROVIDER`, `STORAGE_PATH`, `S3_*` | Document storage |
| `DOMAIN` | Public host name (production only) |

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
cd backend && uv run pytest -n 3
```

Lint, format check, and type-check:

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app eval seed perf
```

Frontend unit tests, lint, types, and formatting:

```bash
cd frontend && pnpm test && pnpm lint && pnpm typecheck && pnpm format:check
```

End-to-end tests of the student, staff, and administrator journeys, in a separate, disposable Docker stack. Needs Google Chrome:

```bash
scripts/e2e.sh
```

API response times with a large amount of generated data, in a separate database:

```bash
cd backend && uv run --env-file ../.env python -m perf.run
```

GitHub Actions runs the backend, frontend, and end-to-end tests for every pull request.

## Evaluating the Assistant

Runs 79 questions against fictional documents in a separate database, and updates the [evaluation report](docs/EVALUATION_REPORT.md):

```bash
cd backend && uv run --env-file ../.env python -m eval.run --sweep
```
