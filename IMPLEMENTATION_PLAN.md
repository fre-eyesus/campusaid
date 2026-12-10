# CampusAid — Implementation Plan

Living checklist for building CampusAid (PRD v1.0). The architecture is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

**Legend:** `[ ]` pending · `[~]` in progress · `[x]` done *and tested* (PRD §20.6: nothing is marked done until it is implemented and verified).

**Current status:** Phase 1 complete. Phase 2 (authentication and authorization) is next.

---

## Working Rules

1. Work one phase at a time. Each phase ends with a verifiable deliverable and passing tests.
2. The backend enforces every permission. Frontend guards are UX only.
3. No secrets in code. `.env.example` is updated whenever a new variable is added.
4. No out-of-scope features (PRD §2.2, §19).
5. After each phase, update this file: tick tasks, record decisions, record test results.

---

## Phase 1 — Project Foundation ✅

**Deliverable:** `docker compose up` runs db, backend, and frontend. The frontend calls `/api/v1/health`, which reports DB and pgvector status. **Verified 2026-12-10.**

- [x] Repo skeleton (`backend/`, `frontend/`, `docs/`), `.gitignore`, `.editorconfig`
- [x] Backend: uv project (Python 3.12), FastAPI app factory, `pydantic-settings` config
- [x] Backend: SQLAlchemy engine/session, base model (UUID PK, UTC timestamps mixin)
- [x] Alembic setup and initial migration that enables the `vector` and `citext` extensions
- [x] Common error envelope, exception handlers, request-ID middleware, structured logging with redaction
- [x] Security headers middleware, CORS allow-list
- [x] `GET /api/v1/health` (DB plus extension check)
- [x] Frontend: Next.js 16 (App Router, TS, Tailwind 4, shadcn/ui), `/api/v1` rewrite proxy, typed API client
- [x] Frontend: design tokens (navy academic palette, Inter/Source Serif), base layout, landing page shell with live service status
- [x] `docker-compose.yml` (db, db-test, backend, frontend) and `.env.example`
- [x] Tooling: ruff and mypy (strict) for the backend, ESLint and Prettier for the frontend, pytest and Vitest wired up
- [x] README: prerequisites, setup, run, migrations, testing

**Exit tests:** health endpoint integration test, migration up/down test, frontend build passes.

**Deferred on purpose:** the landing page has no Sign in / Register buttons yet. Those pages arrive in Phase 2, and the PRD forbids placeholder buttons.

## Phase 2 — Authentication and Authorization

**Deliverable:** Students can register, log in, and log out. Role-based routes work and are enforced in the backend.

- [ ] Models: `users`, `departments`, `refresh_tokens`, `password_reset_tokens` and their migration
- [ ] Argon2id hashing and password strength policy (min 10 chars, mixed classes, not equal to email)
- [ ] `POST /auth/register` (student only, unique email and student ID, role never accepted from input)
- [ ] `POST /auth/login`, which sets the access, refresh, and CSRF cookies; generic error message; updates `last_login_at`
- [ ] `POST /auth/refresh` (rotation plus reuse detection that revokes the token family)
- [ ] `POST /auth/logout` (revokes the refresh token and clears cookies)
- [ ] `POST /auth/forgot-password` and `POST /auth/reset-password` (hashed, single-use, 30-minute token, `EmailSender` abstraction, no account enumeration)
- [ ] `GET /auth/me`, `GET/PATCH /users/me` (no editable role or student ID)
- [ ] Dependencies: `current_user`, `require_role`, `require_permission`
- [ ] CSRF double-submit middleware
- [ ] Rate limiter on auth routes
- [ ] Audit logging service and hooks for login, registration, and password reset
- [ ] Frontend: login, register, forgot/reset password pages (RHF + Zod), auth context, role redirect, `middleware.ts` guards
- [ ] Tests: unit (hashing, policy, token rotation) and integration (full auth flow, CSRF rejection, rate limit, inactive user blocked)

## Phase 3 — Core Data and Services

**Deliverable:** All relational models and the shared service layer are in place and tested.

- [ ] Models and migrations: `course_inquiries`, `transcript_requests`, `transcript_request_types`, `request_responses`, `request_status_history`, `notifications`, `audit_logs` (append-only grants)
- [ ] Admin user management: `GET/POST /admin/users`, `PATCH /admin/users/{id}`, `PATCH /admin/users/{id}/status`
- [ ] Department CRUD (`/admin/departments`)
- [ ] Transcript request type CRUD (`/admin/transcript-request-types`)
- [ ] Shared request status machine and transition validation
- [ ] Notification service and `GET /notifications`, `PATCH /notifications/{id}/read`, `PATCH /notifications/read-all`
- [ ] Object-policy helpers (student-owner, staff-assigned/department, admin-all) returning 404 on denial
- [ ] Tests: status machine table tests, policy matrix tests, admin endpoints

## Phase 4 — Document Management and Ingestion

**Deliverable:** An admin uploads a PDF or TXT file. The worker extracts, chunks, embeds, and stores it, and the status is visible.

- [ ] `StorageBackend` (local plus S3 stub with interface tests)
- [ ] Models: `documents`, `document_chunks` (`vector(1536)`, HNSW index), `ingestion_jobs`
- [ ] Upload validation: extension, magic bytes, size, SHA-256 duplicate, empty/unparseable rejection
- [ ] `EmbeddingProvider` interface: OpenAI-compatible and deterministic fake
- [ ] Extraction (pypdf per page, UTF-8 TXT), cleaning, heading detection
- [ ] Token-aware chunker (800/150, configurable, paragraph and section aware)
- [ ] Worker: job claim (`SKIP LOCKED`), retries, failure status, and an admin notification on failure
- [ ] Atomic reprocessing and versioning (`supersedes_id`, `is_current_version` flip)
- [ ] Admin endpoints: upload, list/search/filter, detail, metadata patch, approve, activate/deactivate, reprocess, delete
- [ ] Audit log entries for all document actions
- [ ] Fictional sample documents in `backend/seed/documents/`, each with a "SAMPLE – NOT OFFICIAL POLICY" banner
- [ ] Tests: chunker unit tests, validator fuzz cases (fake PDF, binary as `.txt`, empty, oversized, duplicate), ingestion integration test

## Phase 5 — RAG Assistant

**Deliverable:** Students ask questions and get grounded answers with valid citations, or a proper refusal.

- [ ] `LLMProvider` interface: OpenAI-compatible (JSON mode) and scripted fake
- [ ] Models: `conversations`, `messages`, `message_citations`
- [ ] Query normalization and follow-up condensation
- [ ] Retrieval: pgvector cosine top-k with eligibility predicate, returning scores
- [ ] Evidence gate (threshold plus minimum supporting chunks)
- [ ] Context builder with untrusted-source delimiting and escaping
- [ ] System prompt (PRD §5.6 rules 1–8) and strict JSON output schema
- [ ] Citation validator and backend-built citations
- [ ] Conflict flag handling
- [ ] Provider timeouts, retries, and `503 AI_UNAVAILABLE`
- [ ] Conversation endpoints (create, list, get, delete, post message) with ownership checks
- [ ] `GET /documents/{id}/chunks/{chunk_id}` for the citation panel
- [ ] Rate limit on message endpoint; `retrieval_meta` returned to admins only
- [ ] Tests: refusal gates, citation validator (hallucinated label dropped), prompt-injection document, provider failure path, ownership

## Phase 6 — Student Service Workflows

**Deliverable:** End-to-end inquiry and transcript request lifecycles with responses, history, and notifications.

- [ ] Inquiries: submit (with optional attachment plus validation), `GET /inquiries/my`, staff list (filter by status, search by student ID or title), detail, update, respond (public or internal), status change
- [ ] Transcripts: submit (snapshot fields, configurable type), `GET /transcript-requests/my`, staff list, detail, update, respond, status change, completion notes
- [ ] Admin assignment endpoints and notifications to assigned staff
- [ ] Student reply while in `waiting_for_student` moves the request back to `under_review`
- [ ] Idempotency keys on submit
- [ ] Internal notes never serialized to students (tested)
- [ ] Notifications for every event in PRD FR-027
- [ ] Tests: full lifecycle integration tests, IDOR tests (student A vs B, staff from another department)

## Phase 7 — Frontend Dashboards and UI

**Deliverable:** A complete, responsive UI for all three roles with no dead buttons.

- [ ] App shells per role (sidebar on desktop, drawer on mobile), notification bell
- [ ] Landing page (features, assistant explainer, services, CTA, footer)
- [ ] Student dashboard (welcome, shortcuts, recent requests, notification summary)
- [ ] AI assistant page: conversation list, new/delete, message list, citation chips and panel, refusal and conflict styling, loading, empty, and error states
- [ ] Inquiry pages: submit, list, detail with status badge and timeline
- [ ] Transcript pages: submit, list, detail with status badge and timeline
- [ ] Notifications page, profile page
- [ ] Staff dashboard: overview cards, assigned lists, filters, detail with response composer and status control
- [ ] Admin dashboard: stats, users, staff, departments, documents (upload, list, detail, processing status), requests with assignment, activity logs, settings (request types, RAG parameters read-only)
- [ ] Accessibility pass: labels, focus order, keyboard navigation, contrast, status not shown by colour alone
- [ ] Responsive pass at 360, 768, 1024, and 1440 px with no horizontal overflow
- [ ] Vitest component tests

## Phase 8 — Evaluation and Security

**Deliverable:** `docs/EVALUATION_REPORT.md` and `docs/SECURITY_REPORT.md` containing real measured numbers.

- [ ] Evaluation dataset (60 or more hand-verified cases across all 6 categories)
- [ ] Eval runner: retrieval metrics, citation auto-checks, refusal metrics, JSON reports
- [ ] Human review sheet for correctness and groundedness
- [ ] Parameter sweep (chunk size × top-k × threshold), then pick the defaults
- [ ] Security suite: role × endpoint access matrix, role escalation, IDOR, CSRF, rate limits, malicious uploads, SQLi/XSS payloads, prompt-injection documents, secret exposure checks
- [ ] Fix findings and record mitigations
- [ ] Write both reports, including known limitations

## Phase 9 — Finalization

**Deliverable:** A deployment-ready app with a demo dataset.

- [ ] Seed script: 1 admin, 2 or more staff, several students, departments, sample inquiries and requests, sample documents (all marked fictional)
- [ ] Playwright E2E for the student, staff, and admin journeys (PRD §11.7)
- [ ] Performance check: API p95 under 500 ms (non-AI), AI under 10 s; pagination verified
- [ ] Production Dockerfiles (multi-stage), compose prod profile, S3 storage verified
- [ ] README completed (features, stack, architecture, env, Docker, testing, demo accounts)
- [ ] Architecture diagrams finalized (system, ER, RAG, workflows, deployment)
- [ ] Known limitations section

---

## Technical Decisions Log

| Date | Decision | Reason |
|---|---|---|
| 2026-12-10 | Modular monolith plus a DB-backed ingestion worker | PRD §7.7, async ingestion without extra infrastructure |
| 2026-12-10 | Cookie JWT (access + rotating refresh) with double-submit CSRF, proxied through Next.js rewrites | Tokens unreadable by JS; same-origin cookies |
| 2026-12-10 | Argon2id | PRD §10.2 |
| 2026-12-10 | Backend-built citations from `S#` labels and strict JSON LLM output | Makes fabricated citations impossible |
| 2026-12-10 | Two-gate refusal (retrieval score plus model answerability with a valid citation) | PRD §5.8: similarity alone is not enough |
| 2026-12-10 | Fake embedding and LLM providers for tests | Deterministic, offline CI |
| 2026-12-10 | Next.js 16 with `output: "standalone"`; the backend address is baked into rewrites at build time (`BACKEND_URL` build arg) | Standalone keeps the image small; rewrites keep the API same-origin |
| 2026-12-10 | `CORS_ORIGINS` accepts a comma-separated list or a JSON list (`NoDecode`) | The default pydantic-settings JSON parsing crashed on the plain comma-separated value |
| 2026-12-10 | Separate `db-test` service (port 5433, tmpfs) for automated tests | Tests freely migrate up and down without touching dev data |
| 2026-12-10 | Staff "authorized" scope = assigned to them, or unassigned in their department | Resolves PRD §3.2 ambiguity |

## Known Bugs

_None yet._

## Test Results

### Phase 1 (2026-12-10)

| Check | Result |
|---|---|
| Backend `pytest` (unit + integration on Postgres 16/pgvector) | 12 passed |
| Backend `ruff check`, `ruff format --check`, `mypy --strict app` | Clean |
| Frontend `vitest` (API client) | 5 passed |
| Frontend `eslint`, `tsc --noEmit`, `prettier --check` | Clean |
| Frontend `next build` | Success |
| `docker compose up --build` | db, backend, frontend all healthy; migration `0001` applied |
| `GET /api/v1/health` through the frontend proxy | 200 with `vector` and `citext` both `true`; security headers and request ID present |
| Landing page in browser | Renders with live status "All systems operational"; no horizontal overflow at 375 px |
