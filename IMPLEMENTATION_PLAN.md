# CampusAid — Implementation Plan

Living checklist for building CampusAid (PRD v1.0). The architecture is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

**Legend:** `[ ]` pending · `[~]` in progress · `[x]` done *and tested* (PRD §20.6: nothing is marked done until it is implemented and verified).

**Current status:** Phases 1-7 and 9 complete. Phase 8 still needs an API key to measure the assistant with a real AI model, and people to verify the expected answers and score the real ones.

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

## Phase 2 — Authentication and Authorization ✅

**Deliverable:** Students can register, log in, and log out. Role-based routes work and are enforced in the backend. **Verified 2026-12-11.**

- [x] Models: `users`, `departments`, `refresh_tokens`, `password_reset_tokens` and their migration (`0002`)
- [x] Argon2id hashing and password strength policy (min 10 chars, three of four character classes, must not contain the email name)
- [x] `POST /auth/register` (student only, unique email and student ID, unknown fields such as `role` rejected with 422)
- [x] `POST /auth/login`, which sets the access, refresh, and CSRF cookies; generic error message; updates `last_login_at`
- [x] `POST /auth/refresh` (rotation plus reuse detection that revokes the token family; `rotated_at` separates theft from a normal logout)
- [x] `POST /auth/logout` (revokes the refresh token family and clears cookies)
- [x] `POST /auth/forgot-password` and `POST /auth/reset-password` (hashed, single-use, 30-minute token in the URL fragment; console or SMTP `EmailSender`; no account enumeration; a newer link invalidates older ones; a reset signs out every session)
- [x] `GET /auth/me`, `GET/PATCH /users/me` (role, student ID, email not editable), plus `POST /users/me/password`
- [x] Dependencies: `get_current_user` (role and active status re-read from the DB on every request), `require_role`, `require_permission`
- [x] CSRF double-submit middleware
- [x] Rate limiter on login, registration, and password-recovery routes
- [x] Audit logging service and hooks for login (success and failure), logout, registration, password reset and change, token reuse
- [x] `python -m app.cli create-admin` for the first administrator (password from env or prompt)
- [x] Frontend: login, register, forgot/reset password pages (RHF + Zod), session via TanStack Query, role redirect, `proxy.ts` guards, app shell with account menu, role home pages, profile page
- [x] Tests: unit (hashing, policy, JWT, rate limiter) and integration (full auth flow, CSRF rejection, rate limit, inactive user, refresh rotation and theft detection, password reset)

## Phase 3 — Core Data and Services ✅

**Deliverable:** All relational models and the shared service layer are in place and tested. **Verified 2026-12-11.**

- [x] Models and migration: `course_inquiries`, `transcript_requests`, `transcript_request_types` (3 PRD defaults seeded), `request_responses`, `request_status_history`, `notifications`, `audit_logs` (append-only via trigger)
- [x] Admin user management: `GET/POST /admin/users` (search, role/status/department filters, pagination), `GET/PATCH /admin/users/{id}`, `PATCH /admin/users/{id}/status`. Guards: no self role change or self-deactivation, at least one active admin, students can't be converted, deactivation ends sessions
- [x] Department endpoints: `GET /departments`, `POST/PATCH/DELETE /admin/departments` (delete blocked while in use)
- [x] Transcript request types: `GET /transcript-request-types` (active), `GET/POST/PATCH /admin/transcript-request-types`
- [x] `GET /admin/audit-logs` with filters (pulled forward from Phase 7 so the logs can be checked now)
- [x] Shared request status machine and transition validation
- [x] Status-change service: optimistic guard, history row, student notification, and audit entry in one transaction; admin assignment with staff notification
- [x] Notification service and `GET /notifications`, `PATCH /notifications/{id}/read`, `PATCH /notifications/read-all`
- [x] Object-policy helpers (student-owner, staff-assigned/department, admin-all) returning 404 on denial
- [x] Tests: status machine matrix (all 74 transition pairs), visibility matrix, admin endpoint × role access matrix, IDOR on notifications, audit immutability

**Note:** the HTTP endpoints for inquiries and transcript requests themselves are Phase 6. Phase 3 delivers the models and shared services they will use.

## Phase 4 — Document Management and Ingestion ✅

**Deliverable:** An admin uploads a PDF or TXT file. The worker extracts, chunks, embeds, and stores it, and the status is visible. **Verified 2026-12-25** (API only; the screens are Phase 7).

- [x] `StorageBackend`: local (atomic writes, path-traversal guard) and S3 (tested against a stub, not yet a real bucket)
- [x] Models and migration `0003`: `documents`, `document_chunks` (`vector(1536)`, HNSW index), `ingestion_jobs`
- [x] Upload validation: extension, magic bytes, size, SHA-256 duplicate, damaged/encrypted/empty/image-only rejection
- [x] PDF parsing in a separate process with a timeout, a memory cap, and no access to app secrets
- [x] `EmbeddingProvider` interface: OpenAI-compatible and deterministic fake
- [x] Extraction (pypdf per page, UTF-8 TXT), cleaning (running headers, hyphenation, ligatures), heading detection
- [x] Token-aware chunker (800/150, configurable, sentence and section aware)
- [x] Worker: job claim (`SKIP LOCKED`), retries with backoff, crash recovery, failure status, and a notification to admins and the uploader
- [x] Atomic reprocessing and versioning (the old version stays in use until the new one is processed and approved)
- [x] Endpoints under `/admin/documents`: upload, list/search/filter, detail, versions, chunks, original file, metadata, approval, activate/deactivate, reprocess, delete
- [x] Audit log entries for all document actions
- [x] Five fictional sample documents in `backend/seed/documents/`, each labelled "SAMPLE - NOT OFFICIAL POLICY"
- [x] Tests: chunker, validators, providers, storage, access matrix, versioning, retries, worker crashes

## Phase 5 — RAG Assistant ✅

**Deliverable:** Students ask questions and get grounded answers with valid citations, or a proper refusal. **Verified 2026-12-25 with the offline stand-in model; not yet with a real one** (no API key configured). API only; the chat screen is Phase 7.

- [x] `LLMProvider` interface: OpenAI-compatible (schema-enforced JSON) and an offline fake that quotes the best-matching sentence
- [x] Models: `conversations`, `messages`, `message_citations`
- [x] Query normalization and follow-up condensation
- [x] Retrieval: pgvector cosine top-k with eligibility predicate, returning scores
- [x] Evidence gate (threshold plus minimum supporting chunks)
- [x] Context builder with untrusted-source delimiting and escaping
- [x] System prompt (PRD §5.6 rules 1–8) and strict JSON output schema
- [x] Citation validator and backend-built citations
- [x] Conflict flag handling
- [x] Provider timeouts, retries, and `503 AI_UNAVAILABLE`
- [x] Conversation endpoints (create, list, get, delete, post message) with ownership checks
- [x] `GET /documents/{id}/chunks/{chunk_id}` for the citation panel
- [x] Rate limit on message endpoint; `retrieval_meta` returned to admins only
- [x] Tests: refusal gates, citation validator (hallucinated label dropped), prompt-injection document, provider failure path, ownership

## Phase 6 — Student Service Workflows ✅

**Deliverable:** End-to-end inquiry and transcript request lifecycles with responses, history, and notifications. **Verified 2026-12-25** (API only; the screens are Phase 7).

- [x] Inquiries: submit (with optional attachment plus validation), `GET /inquiries/my`, staff list (filter by status, search by student ID or title), detail, update, respond (public or internal), status change
- [x] Transcripts: submit (snapshot fields, configurable type), `GET /transcript-requests/my`, staff list, detail, update, respond, status change, completion notes
- [x] Admin assignment endpoints and notifications to assigned staff
- [x] Student reply while in `waiting_for_student` moves the request back to `under_review`
- [x] Idempotency keys on submit
- [x] Internal notes never serialized to students (tested)
- [x] Notifications for every event in PRD FR-027
- [x] Tests: full lifecycle integration tests, IDOR tests (student A vs B, staff from another department)
- [x] Staff can link official documents to a reply (PRD §2.1 C); `GET /documents` lists the documents in force for every signed-in user
- [x] Open requests return to the department's shared list when their staff member is deactivated or promoted
- [x] Administrators are notified about changes to administrator access and when the AI assistant is down (once until read)

## Phase 7 — Frontend Dashboards and UI ✅

**Deliverable:** A complete, responsive UI for all three roles with no dead buttons. **Verified 2026-12-25.**

- [x] App shells per role (sidebar on desktop, drawer on mobile), notification bell
- [x] Landing page (features, assistant explainer, services, CTA, footer)
- [x] Student dashboard (welcome, shortcuts, recent requests, notification summary)
- [x] AI assistant page: conversation list, new/delete, message list, citation chips and panel, refusal and conflict styling, loading, empty, and error states
- [x] Inquiry pages: submit, list, detail with status badge and timeline
- [x] Transcript pages: submit, list, detail with status badge and timeline
- [x] Notifications page, profile page
- [x] Staff dashboard: overview cards, assigned lists, filters, detail with response composer and status control
- [x] Admin dashboard: stats, users, staff, departments, documents (upload, list, detail, processing status), requests with assignment, activity logs, settings (request types, RAG parameters read-only)
- [x] Accessibility pass: labels, focus order, keyboard navigation, contrast, status not shown by colour alone
- [x] Responsive pass at 360, 768, 1024, and 1440 px with no horizontal overflow
- [x] Vitest component tests
- [x] Dashboard endpoints (`/student/dashboard`, `/staff/dashboard`, `/admin/dashboard`), read-only `/admin/settings`, and names in the activity log
- [x] Library of official documents in force, for every signed-in user

## Phase 8 — Evaluation and Security (waiting for an API key)

**Deliverable:** `docs/EVALUATION_REPORT.md` and `docs/SECURITY_REPORT.md` containing real measured numbers. **The security report is complete. The evaluation is built and has offline baseline numbers only.**

- [x] Evaluation dataset: 79 cases across all 6 categories plus malicious input, with evidence quotes checked against the documents
- [ ] **A person verifies the dataset's expected answers** (drafted by the coding agent)
- [x] Eval runner: retrieval metrics, citation auto-checks, refusal metrics, JSON reports
- [x] Human review sheet for correctness and groundedness, and its summary
- [x] Parameter sweep (chunk size × top-k × threshold)
- [ ] **Measure the real assistant** and pick the similarity threshold (needs `OPENAI_API_KEY`; one command, see the evaluation report)
- [ ] **A person scores the real answers** in the review sheet
- [x] Security suite: role × endpoint matrix for every endpoint, role escalation, IDOR, CSRF, rate limits, malicious uploads, SQLi/XSS payloads, prompt-injection documents, secret exposure checks
- [ ] Prompt-injection resistance of a real model (part of the evaluation)
- [x] Six findings fixed and recorded
- [x] Both reports written, including known limitations

## Phase 9 — Finalization ✅

**Deliverable:** A deployment-ready app with a demo dataset. **Verified 2026-12-26.**

- [x] Demo data (`python -m seed.demo`): 1 admin, 2 staff, 4 students, departments, 5 inquiries, 3 transcript requests, 5 document versions, all fictional
- [x] Playwright E2E for the student, staff, and admin journeys (PRD §11.7), plus every page, accessibility, and sessions
- [x] Performance check: API p95 under 500 ms with 40,000 requests in the database
- [ ] AI answers under 10 s with a real provider (needs an API key; part of the evaluation)
- [x] Production overlay with HTTPS, tested from a clean checkout; S3 storage verified against a local S3 server
- [x] GitHub Actions for every pull request
- [x] README completed (features, stack, architecture, env, Docker, testing, demo accounts, deployment)
- [x] Architecture diagrams finalized (system, ER, RAG, workflows, deployment)
- [x] Known limitations section

---

## Technical Decisions Log

| Date | Decision | Reason |
|---|---|---|
| 2026-12-10 | Modular monolith plus a DB-backed ingestion worker | PRD §7.7, async ingestion without extra infrastructure |
| 2026-12-10 | Cookie JWT (access + rotating refresh) with double-submit CSRF, same-origin | Tokens unreadable by JS; same-origin cookies |
| 2026-12-10 | Argon2id | PRD §10.2 |
| 2026-12-10 | Backend-built citations from `S#` labels and strict JSON LLM output | Makes fabricated citations impossible |
| 2026-12-10 | Two-gate refusal (retrieval score plus model answerability with a valid citation) | PRD §5.8: similarity alone is not enough |
| 2026-12-10 | Fake embedding and LLM providers for tests | Deterministic, offline CI |
| 2026-12-10 | Next.js 16 with `output: "standalone"`; the backend address is baked into rewrites at build time (`BACKEND_URL` build arg) | Standalone keeps the image small; rewrites keep the API same-origin |
| 2026-12-10 | `CORS_ORIGINS` accepts a comma-separated list or a JSON list (`NoDecode`) | The default pydantic-settings JSON parsing crashed on the plain comma-separated value |
| 2026-12-10 | Separate `db-test` service (port 5433, tmpfs) for automated tests | Tests freely migrate up and down without touching dev data |
| 2026-12-10 | Staff "authorized" scope = assigned to them, or unassigned in their department | Resolves PRD §3.2 ambiguity |
| 2026-12-11 | nginx `gateway` service is the single entry point in Docker (`/api/` → backend, rest → frontend) | The Next.js rewrite proxy drops the client IP, which made every user share one rate-limit bucket and logged the frontend's IP in audits. Rewrites remain for `pnpm dev` |
| 2026-12-11 | `audit_logs` append-only enforced by a trigger rather than DB role grants | Works with a single app DB role; tested |
| 2026-12-11 | Refresh tokens record `rotated_at`; only replaying a *rotated* token counts as theft | Otherwise a stale cookie after logout or deactivation would raise false theft alerts |
| 2026-12-11 | Reset links carry the token in the URL fragment (`#token=`) | Fragments are never sent to servers or in `Referer` headers |
| 2026-12-11 | Input schemas use `extra="forbid"` | Fields like `role` can't be smuggled into registration or profile updates (422) |
| 2026-12-11 | Test and seed emails use `example.edu` | `email-validator` rejects special-use domains such as `.test` and `.local` |
| 2026-12-25 | Upload queues processing at once; approval is a separate step that requires successful processing | PRD Workflow B: the administrator reviews the result before approving |
| 2026-12-25 | Document versions share a `series_id`; a partial unique index allows one current version | The database itself prevents two versions being retrieved together |
| 2026-12-25 | Withdrawing or deleting a current version does not bring the previous one back | Outdated rules must never return silently; upload or approve a version explicitly |
| 2026-12-25 | Every chunk stores its `embedding_model` | Vectors from different models aren't comparable; Phase 5 retrieval must filter on it |
| 2026-12-25 | Staff with `can_manage_documents` get every document action, including approval | PRD §3.2 grants "document-management permission" as a whole |
| 2026-12-25 | Tests run in parallel, one database per process (`pytest -n 3`) | Keeps the growing suite under 20 seconds |
| 2026-12-25 | Refusals use one fixed text written by the app, not the model | A model that can't answer may still guess in its explanation |
| 2026-12-25 | Citations store copies of the passage and title, plus an `is_current` flag when read | Old answers keep their evidence, and readers can see when a source has been replaced |
| 2026-12-25 | Conversations are private even from administrators | PRD §3.4 lists history as "Own" for every role |
| 2026-12-25 | Emails and the student's own name and ID are removed from text sent to AI providers | PRD §10.3 |
| 2026-12-25 | One 55-second budget covers every provider call for an answer | The user always gets the app's own error, not a gateway timeout |
| 2026-12-25 | Contradicting documents are reported with both sources instead of refused | PRD §5.9; it conflicts with the last refusal case in §5.8, and showing both is more useful |
| 2026-12-25 | Rejecting a request or asking for information requires a note, which the student sees | A bare "Rejected" or "Waiting" leaves the student stuck |
| 2026-12-25 | A transcript request takes the student's name and ID from their account, not the form | Nobody can request a transcript in someone else's name |
| 2026-12-25 | Students can edit a request only while it is `submitted`; afterwards they reply instead | Staff never work from text that changes under them |
| 2026-12-25 | Closed requests accept internal notes only | A new problem gets a new request with its own history |
| 2026-12-25 | New requests notify the assignee, else the department's staff, else administrators | A request always reaches someone |
| 2026-12-25 | Student and staff responses use separate output models | Internal notes and assignment details can't leak through a forgotten filter |
| 2026-12-25 | All roles share the same addresses for requests (`/inquiries/{id}`), with a view per role | Notification links work for everyone |
| 2026-12-25 | List filters live in the URL | They survive reloads, links, and the back button |
| 2026-12-25 | Forms start over after submission, and signing out does a full page load | Next.js keeps visited pages alive with their state: a reused form would be dropped as a duplicate, and a typed password stayed in the page |
| 2026-12-25 | Answers are rendered as plain text with a small formatter, not as Markdown or HTML | Nothing in an answer can become markup |
| 2026-12-25 | The endpoint access matrix is generated from the application's own route list | A new endpoint can't be forgotten: tests fail until its access is decided |
| 2026-12-25 | Evaluation uses a separate `<database>_eval` database and refuses to clear any other | It empties the database it uses |
| 2026-12-25 | Precision@5 is reported next to the best value the dataset allows | PRD §11.2 asks for 0.70, but most questions have one relevant passage, so 0.20 is the maximum for them |
| 2026-12-26 | Browser tabs take turns renewing the session (Web Locks) | Every renewal replaces the token, so overlapping renewals signed the user out |
| 2026-12-26 | Production uses Caddy as the gateway; development keeps nginx | Automatic HTTPS certificates without extra tools |
| 2026-12-26 | End-to-end tests run in their own Docker project with in-memory data | They can't touch development data, and always start the same way |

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

### Phases 2-3 (2026-12-11)

| Check | Result |
|---|---|
| Backend `pytest` (unit + integration on Postgres 16/pgvector) | 192 passed |
| Backend `ruff check`, `ruff format --check`, `mypy --strict app` | Clean |
| Frontend `vitest` (API client, session refresh, redirects, validation) | 20 passed |
| Frontend `eslint`, `tsc --noEmit`, `prettier --check`, `next build` | Clean |
| `docker compose up --build` | db, backend, frontend, gateway healthy; migration `0002` applied |
| Browser: register → student dashboard | Works; student ID normalised; only `ca_csrf` readable by JS |
| Browser: student opens `/admin` | Redirected to `/dashboard`; `GET /api/v1/admin/users` returns 403 |
| Browser: sign out, open `/profile` | Cookies cleared; redirected to `/login?next=/profile` |
| Browser: wrong password, then admin sign-in | Generic error; then returned to `/profile` |
| Browser: profile edit, admin API without CSRF header | Saved with toast; 403 `CSRF_FAILED` |
| Browser: forgot → emailed link → reset → sign in | Old password 401, new password 200; token removed from address bar |
| Audit IP through gateway | Real client IP recorded; spoofed `X-Forwarded-For` overwritten |
| Mobile 375 px (dashboard, profile) | No horizontal overflow (fixed a header overflow found during this check) |

### Phase 4 (2026-12-25)

| Check | Result |
|---|---|
| Backend `pytest -n 3` | 267 passed |
| Backend `ruff check`, `ruff format --check`, `mypy --strict app` | Clean |
| `alembic check` | Models and migrations match |
| Docker: upload without an API key | Status `failed` with a clear reason; admin notified |
| Docker: reprocess, approve, new version (offline fake embeddings) | 5 sample documents indexed; guide v2 replaced v1 on approval |
| Docker: duplicate upload; student access | 409; 403 |

**Not yet tested:** real OpenAI embeddings (no API key configured) and a real S3 bucket.

### Phase 5 (2026-12-25)

| Check | Result |
|---|---|
| Backend `pytest -n 3` | 320 passed |
| Backend `ruff check`, `ruff format --check`, `mypy --strict app`, `alembic check` | Clean |
| Docker, offline stand-in: three answerable questions | Correct answers with the right section and page, from the current guide version |
| Docker, offline stand-in: two unanswerable questions | Refused |
| Docker, offline stand-in: "How long does an official transcript take?" | Wrongly refused; the stand-in only matches words |
| Docker: no API key | `503 AI_UNAVAILABLE` |

**Not yet tested:** a real language model. Answer quality, refusal rate, and the similarity threshold are measured and tuned in Phase 8.

### Phase 6 (2026-12-25)

| Check | Result |
|---|---|
| Backend `pytest -n 3` | 350 passed |
| Backend `ruff check`, `ruff format --check`, `mypy --strict app`, `alembic check` | Clean |
| Docker: inquiry with attachment, submitted twice, through to resolved | One request; full history; internal note hidden from the student |
| Docker: transcript request through to completed | Every step works; completion note shown to the student |
| Docker: student and staff notifications | Sent as expected |

### Phase 7 (2026-12-25)

| Check | Result |
|---|---|
| Backend `pytest -n 3` | 356 passed |
| Frontend `vitest` | 33 passed |
| Lint, formatting, and types (both), `next build` | Clean |
| Every page × role at 360, 768, 1024, and 1440 px (148 checks) | No horizontal overflow, console errors, or failed requests |
| axe-core accessibility scan (WCAG 2.1 AA) at 360 and 1440 px | No violations |
| 19 scripted browser tasks as student (phone), staff, and administrator | All pass |

An automated scan doesn't replace a check with a real screen reader, which hasn't been done.

### Phase 8 (2026-12-25)

| Check | Result |
|---|---|
| Backend `pytest -n 3` | 402 passed |
| Frontend `vitest` | 33 passed |
| Lint, formatting, and types (both) | Clean |
| `pip-audit`, `pnpm audit --prod` | No known vulnerabilities |
| Secrets in the git history | None found |
| Browser sweep and 19 scripted tasks with the content security policy | All pass |
| Evaluation with the offline stand-in | Baseline only; see `docs/EVALUATION_REPORT.md` |

### Phase 9 (2026-12-26)

| Check | Result |
|---|---|
| Backend `pytest -n 3` | 405 passed |
| Frontend `vitest` | 35 passed |
| End-to-end tests (`scripts/e2e.sh`) | 11 passed |
| Production stack from a clean checkout | HTTPS redirect, secure cookies, no API docs, real client address logged, 27 MB upload refused, demo data and example key refused |
| S3 storage over HTTP (moto server) | Save, read, delete, and missing file work |

**Response times** with 10 users at once, 400 requests each, on a laptop. The database held 5,000 students, 40,000 requests, and 10,000 passages. PRD target: 500 ms.

| Request | Median | 95th percentile |
|---|---:|---:|
| Student dashboard | 91 ms | 134 ms |
| Staff dashboard | 87 ms | 134 ms |
| Admin dashboard | 122 ms | 193 ms |
| Staff inquiry list | 51 ms | 87 ms |
| Search inquiries | 62 ms | 99 ms |
| Inquiry detail | 47 ms | 90 ms |
| Activity log | 103 ms | 400 ms |
| Assistant, without the AI provider's own time | 175 ms | 217 ms |

**Bugs found by the end-to-end tests and fixed:** a deactivated user was sent back and forth between two pages, and several open tabs could sign each other out.
