# CampusAid — Architecture Plan

Source of truth: PRD v1.0

This document describes how CampusAid is structured and why. Implementation order and progress tracking live in [`IMPLEMENTATION_PLAN.md`](../IMPLEMENTATION_PLAN.md).

---

## 1. Architectural Style

**Modular monolith.** There is one FastAPI backend and one Next.js frontend, backed by one PostgreSQL database with pgvector. The backend is split into domain modules. Each module has its own models, schemas, services, and routes. Modules talk to each other only through service functions, never through another module's routes or ORM internals.

Microservices are out of scope (PRD §7.7). The only process outside the request path is a **background worker** for document ingestion (PRD §10.1). It runs the same codebase with a different entrypoint.

```mermaid
flowchart TB
    subgraph Client
        B[Browser]
    end
    subgraph Frontend["Next.js (TypeScript)"]
        UI[App Router pages + shadcn/ui]
        RW["/api/v1/* rewrite proxy"]
    end
    subgraph Backend["FastAPI modular monolith"]
        API[API routers /api/v1]
        SEC[Auth · RBAC · CSRF · Rate limit]
        subgraph Services
            AUTH[auth]
            USERS[users / departments]
            RAG[rag]
            DOCS[documents]
            INQ[inquiries]
            TR[transcripts]
            NOTIF[notifications]
            AUDIT[audit]
        end
        WORKER[Ingestion worker]
    end
    subgraph Data
        PG[(PostgreSQL + pgvector)]
        FS[(File storage: local / S3)]
    end
    subgraph External
        EMB[Embedding API]
        LLM[LLM API]
    end

    B --> UI --> RW --> API --> SEC --> Services
    Services --> PG
    DOCS --> FS
    DOCS -- enqueue job --> PG
    WORKER -- poll jobs --> PG
    WORKER --> FS
    WORKER --> EMB
    RAG --> EMB
    RAG --> LLM
```

### Key decisions

| # | Decision | Rationale |
|---|---|---|
| D1 | One origin for the browser: in Docker an nginx gateway routes `/api/` to FastAPI and everything else to Next.js; in `pnpm dev`, Next.js `rewrites` do the same | Auth cookies stay first-party and same-origin, so no cross-site cookie issues and CORS stays simple. The gateway also passes the real client IP, which the Next.js rewrite proxy drops. |
| D2 | Auth uses short-lived JWT access cookie (15 min) and a rotating refresh cookie (7 d). Both are `HttpOnly`, `Secure` in prod, `SameSite=Lax` | Tokens are not readable from JS, which protects them from XSS. Refresh rotation plus a server-side refresh-token table allows revocation and logout. |
| D3 | CSRF uses the double-submit pattern: a readable `csrf_token` cookie must be echoed in an `X-CSRF-Token` header on unsafe methods | Required because auth is cookie-based (PRD §10.2). |
| D4 | Passwords are hashed with Argon2id (`argon2-cffi`) | PRD §10.2. |
| D5 | Sync SQLAlchemy 2.0 with psycopg 3, migrations in Alembic | Simpler than async. FastAPI runs sync endpoints in a threadpool, which is enough for capstone load. |
| D6 | Ingestion runs as a DB-backed job queue (`ingestion_jobs` table, `SELECT … FOR UPDATE SKIP LOCKED`) with a separate worker container | Asynchronous processing without adding Redis or Celery infrastructure. |
| D7 | AI providers sit behind `EmbeddingProvider` / `LLMProvider` interfaces (OpenAI-compatible by default, plus a deterministic **fake** provider for tests) | Configurable through env (PRD §5.3, §5.6). Tests and evaluation runs work offline. |
| D8 | Citations are built by the backend from retrieved chunk IDs. The LLM may only reference chunks as `[S1]…[Sn]` | Fabricated citations are impossible by construction (PRD §5.7). |
| D9 | File storage uses a `StorageBackend` interface with `LocalStorage` (dev) and `S3Storage` (prod) | PRD §7.5. |
| D10 | Rate limiting uses an in-process token bucket keyed by IP and user (auth and AI endpoints) | No extra infrastructure. Documented as single-instance only. |

---

## 2. Repository Layout

```
campusaid/
├── backend/
│   ├── pyproject.toml            # uv-managed, Python 3.12
│   ├── alembic.ini
│   ├── alembic/versions/
│   ├── app/
│   │   ├── main.py               # app factory, middleware, routers
│   │   ├── worker.py             # ingestion worker entrypoint
│   │   ├── core/                 # config, security, csrf, rate_limit, errors, logging
│   │   ├── db/                   # engine, session, base model, mixins
│   │   ├── api/
│   │   │   ├── deps.py           # current_user, require_role, require_permission, db
│   │   │   └── v1/               # one router per module
│   │   ├── modules/
│   │   │   ├── auth/             # register, login, refresh, logout, password reset
│   │   │   ├── users/            # profile, admin user mgmt, departments
│   │   │   ├── documents/        # upload, validation, versioning, admin
│   │   │   ├── ingestion/        # extract → clean → chunk → embed → store
│   │   │   ├── rag/              # retrieval, evidence check, prompt, citations
│   │   │   ├── conversations/    # conversations + messages
│   │   │   ├── requests/         # inquiries and transcript requests, one shared workflow
│   │   │   ├── notifications/
│   │   │   ├── audit/
│   │   │   └── dashboard/
│   │   ├── providers/            # embedding/llm interfaces, openai + fake impls
│   │   └── storage/              # local + s3 backends
│   ├── seed/                     # demo data + SAMPLE (fictional) documents
│   ├── eval/                     # evaluation dataset + runner + reports
│   ├── perf/                     # response time measurement
│   └── tests/                    # unit/ integration/ security/
├── frontend/
│   ├── src/app/
│   │   ├── (auth)/               # login, register, forgot/reset password
│   │   └── (app)/                # signed-in pages; requests have one address for all roles
│   ├── src/components/           # ui/ (shadcn), shared/, layout/, assistant/, requests/, admin/
│   ├── src/lib/                  # api client, auth, query keys, zod schemas
│   ├── src/proxy.ts              # route guard (UX only; backend enforces)
│   └── e2e/                      # Playwright journeys
├── docs/                         # this file, evaluation report, security report
├── gateway/                      # nginx (development) and Caddy (production)
├── scripts/e2e.sh                # end-to-end tests in an isolated stack
├── .github/workflows/ci.yml      # checks for every pull request
├── docker-compose.yml            # development; overlays: .prod.yml, .e2e.yml
├── .env.example
├── IMPLEMENTATION_PLAN.md
└── README.md
```

Each backend module follows the same internal shape: `models.py`, `schemas.py`, `service.py`, `router.py`, and optionally `policies.py` for authorization rules. Business logic lives in `service.py`. Routers only parse, authorize, and delegate.

---

## 3. Data Model

All primary keys are UUIDv4 and all timestamps are `timestamptz` in UTC. Foreign keys are enforced. The tables follow PRD §8, plus a few supporting tables marked ★.

```mermaid
erDiagram
    departments ||--o{ users : has
    users ||--o{ conversations : owns
    conversations ||--o{ messages : contains
    messages ||--o{ message_citations : cites
    documents ||--o{ document_chunks : split_into
    document_chunks ||--o{ message_citations : referenced_by
    documents ||--o{ documents : supersedes
    users ||--o{ documents : uploads
    users ||--o{ course_inquiries : submits
    users ||--o{ transcript_requests : submits
    users ||--o{ request_responses : writes
    users ||--o{ request_status_history : changes
    users ||--o{ notifications : receives
    users ||--o{ audit_logs : acts
    users ||--o{ refresh_tokens : holds
    users ||--o{ password_reset_tokens : requests
    documents ||--o{ ingestion_jobs : queued_as
    transcript_request_types ||--o{ transcript_requests : typed_as
```

| Table | Notes beyond PRD §8 |
|---|---|
| `users` | `role` enum(`student`,`staff`,`admin`). Adds `can_manage_documents bool` (staff document permission, PRD §3.2) and `last_login_at`. Unique `email` (citext) and partial unique index on `student_id`. |
| `departments` | As PRD. |
| `conversations`, `messages` | `messages.role` enum(`user`,`assistant`). Adds `is_refusal bool`, `conflict bool`, and `retrieval_meta jsonb` (scores and chunk IDs, exposed only to admins). |
| `message_citations` | Adds `label` (`S1`…) and `section_title`. FKs to `documents` and `document_chunks` use `ON DELETE SET NULL`, and the title and excerpt are copied, so history survives reprocessing and deletion. |
| `documents` | Adds `content_sha256` (duplicate detection), `mime_type`, `size_bytes`, `page_count`, `academic_period`, `series_id` (shared by all versions), `supersedes_id` (self-FK), `is_current_version` (at most one per series), `processing_error`. `approval_status` enum(`pending`,`approved`,`rejected`). `processing_status` enum(`queued`,`processing`,`processed`,`failed`). |
| `document_chunks` | `embedding vector(1536)` with HNSW index (`vector_cosine_ops`). `token_count`, `embedding_model`. Unique (`document_id`,`chunk_index`). |
| `course_inquiries` | Adds `attachment_storage_key`, `attachment_filename`, `attachment_size_bytes` (optional) and `idempotency_key` (prevents duplicate submits). |
| `transcript_requests` | Adds a snapshot of `full_name`, `department`, `program`, `year_of_study`, `student_number`, and `request_type_id` → ★`transcript_request_types` (admin-configurable, PRD §4.5). |
| `request_responses` | `request_type` enum(`inquiry`,`transcript`). `is_internal` notes are never serialized to students. Staff replies can link documents through ★`request_response_documents`. |
| `request_status_history` | Written in the same transaction as every status change. |
| `notifications` | Indexed on (`user_id`,`is_read`,`created_at`). |
| `audit_logs` | Append-only. A trigger rejects UPDATE and DELETE on this table. |
| ★`refresh_tokens` | Stores a hashed token with `family_id` for rotation and reuse detection, plus `revoked_at` and `rotated_at` (only replaying a rotated token counts as theft). |
| ★`password_reset_tokens` | Hashed token, 30-minute expiry, single use. |
| ★`ingestion_jobs` | `status`, `attempts`, `last_error`, `run_after`, `locked_at`. A job whose worker died is taken over after a lease expires; `attempts` then invalidates the old worker's late result. |

**Retrieval eligibility** is one SQL predicate used everywhere:
`approval_status = 'approved' AND processing_status = 'processed' AND is_active AND is_current_version`.

---

## 4. Security and Access Control (Domain 3)

### 4.1 Request pipeline

```
Request → Security headers → CORS (allow-list) → Rate limiter → CSRF check (unsafe methods)
        → Auth (decode access cookie) → Route dependency: require_role / require_permission
        → Pydantic validation → Service (ownership/assignment policy) → Response (no internals)
```

### 4.2 Authorization model

- **Role gates** run at the router: `require_role("admin")`, `require_role("staff","admin")`.
- **Permission flags** cover cases like staff document management: `require_permission("documents:manage")` passes for admins, or for staff with `can_manage_documents`.
- **Object policies** run in the service and enforce ownership and assignment:
  - Student → only rows where `student_id == current_user.id`.
  - Staff → only rows where `assigned_staff_id == current_user.id` **or** rows in the staff member's department that are unassigned. This is the meaning of "authorized" in the PRD, and the rule is documented.
  - Admin → all rows.
- An object the caller may not see returns **404, not 403**, so request IDs can't be probed (IDOR protection, PRD §10.2).
- Students can't set `role`, `student_id`, `is_active`, or `can_manage_documents`. Pydantic input schemas simply don't include those fields (no mass assignment).

### 4.3 Other controls

| Threat | Control |
|---|---|
| SQL injection | ORM or bound parameters only. No string-built SQL, including vector queries. |
| XSS | React escaping. Assistant markdown is rendered with a sanitizing renderer, no raw HTML. CSP on the API and on pages (inline scripts allowed, which Next.js needs). |
| CSRF | Double-submit token (D3) plus `SameSite=Lax`. |
| Brute force | Rate limits: login 5/min/IP+email, register 3/min/IP, AI messages 20/min/user. Responses use a generic "invalid credentials" message. |
| Malicious uploads | Extension allow-list, magic-byte sniff (`%PDF-`, UTF-8 text check), size cap (20 MB), page cap, PDF parsing in a separate process with a timeout, a memory cap, and no secrets in its environment, random storage keys, files never served inline from a user path. |
| Secrets | Env-only via `pydantic-settings`. Nothing secret goes in `NEXT_PUBLIC_*`. `.env` is git-ignored. |
| Sensitive logging | Structured logs redact `password`, `token`, request bodies, and prompt contents. |
| Privacy in prompts | Only the question, prior turns, and document chunks go to the LLM. No name, email, or student ID. |

---

## 5. RAG Design (Domain 1)

### 5.1 Ingestion pipeline (worker)

```mermaid
flowchart LR
    U[Upload API] --> V[Validate: ext, magic bytes, size, sha256 dup]
    V --> S[Store original file]
    S --> J[(ingestion_jobs)]
    J --> W[Worker]
    W --> X[Extract text per page<br/>pypdf / utf-8]
    X --> C[Clean: dehyphenate, normalize whitespace,<br/>strip headers/footers]
    C --> H[Detect section headings]
    H --> K[Chunk: ~800 tok, 150 overlap,<br/>paragraph/section aware]
    K --> E[Embed in batches]
    E --> P[(document_chunks + vector)]
    P --> D[status = processed]
    W -- error --> F[status = failed + admin notification]
```

- The **token counter** is `tiktoken` (`cl100k_base`). `CHUNK_SIZE_TOKENS`, `CHUNK_OVERLAP_TOKENS`, and `EMBEDDING_DIM` come from env.
- The **chunker** packs paragraphs up to the size limit. A paragraph longer than the limit is split on sentences. It never crosses a detected section boundary unless the section is tiny. Each chunk keeps its `page_number` (first page) and `section_title`.
- **Section labels:** sections stand alone unless they are tiny, so a citation names the section the text came from.
- **Reprocessing** deletes and re-inserts chunks in a single transaction, so retrieval never sees a half-indexed document.
- **Versioning:** uploading with `supersedes_id` creates version n+1. When it is approved and processed, the old version's `is_current_version` is flipped to false in the same transaction.

**From upload to use**

```mermaid
stateDiagram-v2
    [*] --> Queued: upload passes validation
    Queued --> Processing: worker picks it up
    Processing --> Queued: temporary problem, tried again
    Processing --> Failed: administrators are notified
    Failed --> Queued: reprocess
    Processing --> Processed
    Processed --> InForce: a person reviews the text and approves
    Processed --> NotApproved: declined
    InForce --> Replaced: a newer version is approved
    InForce --> Deactivated
    Deactivated --> InForce: activated again
```

The assistant uses documents only while they are in force.

### 5.2 Question-answering pipeline

```mermaid
flowchart LR
    Q[Question] --> N[Validate + normalize<br/>len ≤ 1000]
    N --> R[Condense follow-up into<br/>standalone query using last turns]
    R --> EQ[Embed query]
    EQ --> VS[pgvector cosine top-k<br/>eligibility filter]
    VS --> T{max score ≥ threshold?}
    T -- no --> REF[Refusal]
    T -- yes --> CTX[Build context: chunks wrapped as<br/>&lt;source id=S1&gt; untrusted data]
    CTX --> LLM[LLM: JSON answer<br/>{answerable, answer, used_sources}]
    LLM --> CV{Citation validation}
    CV -- answerable=false / no valid sources --> REF
    CV -- ok --> OUT[Answer + backend-built citations]
```

- **Follow-ups (FR-012):** a cheap LLM call rewrites the latest question into a standalone query using the last 4 turns. Only retrieval uses the rewritten query. The answer still has to come from retrieved evidence.
- **Evidence sufficiency (PRD §5.8)** has two gates:
  1. a retrieval gate: `top_score ≥ SIMILARITY_THRESHOLD`, with at least `MIN_SUPPORTING_CHUNKS` above `threshold − margin`;
  2. a generation gate: the model must return `answerable: true` **and** cite at least one valid `S#` that was actually supplied.

  Either gate failing produces the standard refusal text with a next-step suggestion.
- **Prompt-injection resistance:** the system prompt sits in the system role. Chunks go in the user turn inside delimited `<source>` blocks, with an explicit instruction that source text is data. Any tag look-alikes inside chunk text are escaped. The output is a strict JSON schema, so an injected "ignore previous instructions" can't change what the response contains.
- **Citations (D8):** `used_sources` is intersected with the supplied set. Unknown labels are dropped and logged as a citation-validation failure. Each citation is built from the DB row: title, page, section, excerpt.
- **Conflicts (PRD §5.9):** the prompt requires an explicit `conflict` flag when sources disagree. Retrieval prefers `is_current_version`. If the flag is set, the UI shows both sources plus a "confirm with department" notice.
- **Privacy:** email addresses and the student's own name and ID are removed from everything sent to a provider.
- **Failures (PRD §5.10):** provider calls have timeouts (embed 10 s, LLM 25 s) and 2 retries, all within a 55 s budget per question. If they fail, the API returns `503 AI_UNAVAILABLE` with a friendly message, never a fabricated answer. The user message is still saved.
- **Response shape:** `{ conversation, question, answer }`, where `answer` is a message: `{ id, content, is_refusal, conflict, citations[], created_at, retrieval_meta }`. `retrieval_meta` is null except for admins.

### 5.3 Configuration

| Env var | Default |
|---|---|
| `LLM_PROVIDER` | `openai` (`fake` for tests) |
| `LLM_BASE_URL` | `https://api.openai.com/v1` |
| `LLM_MODEL` | configurable |
| `EMBEDDING_MODEL` | `text-embedding-3-small` |
| `EMBEDDING_DIM` | `1536` |
| `RAG_TOP_K` | `5` |
| `RAG_SIMILARITY_THRESHOLD` | tuned in Phase 8; start `0.35` |
| `CHUNK_SIZE_TOKENS` / `CHUNK_OVERLAP_TOKENS` | `800` / `150` |

A reranker can later be added as an optional `Reranker` step between VS and T. It is not built in v1.

---

## 6. AI Evaluation (Domain 2)

Lives in `backend/eval/`, runnable as `uv run python -m eval.run --suite all`.

- **Dataset:** `eval/dataset.jsonl`, hand-verified against the **sample** documents. Each case has `id`, `category` (answerable / multi-section / unanswerable / ambiguous / conflicting / follow-up), `question` (or `turns[]`), `should_answer`, `expected_doc`, `expected_pages`, `expected_evidence`, and `answer_requirements[]`. Target is 60 or more cases, at least 15 of them unanswerable.
- **Retrieval metrics:** Precision@5, Recall@5, Hit Rate@5, and MRR, computed against expected chunks or pages.
- **Answer metrics:** correctness and groundedness are scored by a human rubric (0–2). An optional LLM-judge pre-score is clearly labelled as secondary.
- **Citation accuracy:** automatic checks (citation exists, was retrieved, page matches) plus human support review.
- **Refusal metrics:** correct-refusal rate on unanswerable cases and false-refusal rate on answerable ones.
- **Parameter sweep:** chunk size {500, 800, 1000} × top-k {3, 5, 8} × threshold. Results go to `eval/reports/*.json` and get summarized in `docs/EVALUATION_REPORT.md`.

Targets (PRD §11): Recall@5 ≥ 0.85, P@5 ≥ 0.70, Hit@5 ≥ 0.85, MRR ≥ 0.75, citation accuracy ≥ 95%, correct refusal ≥ 95%.

---

## 7. Service Requests

Inquiries and transcript requests share a single **status machine** module. Transitions are explicit and validated server-side:

```
Inquiry:    submitted → under_review → {waiting_for_student ⇄ under_review} → resolved | rejected
Transcript: submitted → under_review → {waiting_for_student ⇄ under_review}
            → approved → ready_for_collection → completed
            under_review → rejected
```

Every transition runs one transaction that does three things:

1. updates the request row, guarded by `WHERE status = :expected` (optimistic check);
2. inserts `request_status_history`;
3. inserts notifications and the audit log entry.

Rejecting a request or asking the student for information requires a note, which the student sees. Closed requests accept internal notes only.

A student replying while the request is `waiting_for_student` automatically moves it to `under_review` and notifies the assigned staff member. Admins assign requests to staff. Unassigned requests are visible to staff in the matching department. New requests and student replies notify the assignee, else the department's staff, else administrators. When a staff member is deactivated or promoted, their open requests return to the department's list.

```mermaid
sequenceDiagram
    actor S as Student
    participant A as CampusAid
    actor T as Department staff
    S->>A: Submit inquiry or transcript request
    A-->>S: "Received" notification
    A-->>T: "New request" notification
    T->>A: Start review
    A-->>S: Status notification
    opt Something is missing
        T->>A: Waiting for student, with a note
        A-->>S: "Needs more information"
        S->>A: Reply
        A->>A: Back to under review
        A-->>T: "New reply" notification
    end
    T->>A: Reply, optionally with linked documents
    A-->>S: "New reply" notification
    T->>A: Resolve, approve, complete, or reject with a note
    A-->>S: Status notification
```

---

## 8. Frontend Architecture

- **Stack:** Next.js App Router with TypeScript, Tailwind, shadcn/ui, TanStack Query (server state), React Hook Form with Zod (forms, with schemas that mirror the backend).
- **API client:** `lib/api.ts` is a typed `fetch` wrapper (`credentials: 'include'`). It adds `X-CSRF-Token`, handles 401 with a single refresh attempt and retry, and normalizes the error envelope.
- **Route guards:** `proxy.ts` (session present) and `RequireAuth` (role) redirect for UX only. The backend is authoritative.
- **Layout:** one signed-in shell whose navigation depends on the role (sidebar on desktop, drawer on mobile). Request pages have the same address for every role and show a view per role.
- **Kept-alive pages:** Next.js Cache Components keep recent pages mounted, so forms are reset after submission (`useFresh`) and signing out reloads the app.
- **Chat UI:** conversation sidebar, message list, assistant bubble with inline `[S1]` chips, a citation panel (sheet) showing title, page, section, and excerpt, a distinct refusal style, a conflict banner, and loading, empty, and error states.
- **Design tokens:** one academic palette (deep navy primary, neutral greys, semantic status colours). Status badges always carry text and an icon, never colour alone. The design follows the PRD's no-clutter guidance.

---

## 9. API Conventions

- Prefix `/api/v1`. OpenAPI is served at `/api/docs` (disabled in prod unless `EXPOSE_DOCS=true`).
- Lists use `?page=&page_size=` (max 100) and return `{ items, page, page_size, total }`.
- Errors always use `{ "error": { "code": "STRING_CODE", "message": "human text", "details": {...}? } }`.
- Write endpoints for requests accept an `Idempotency-Key` header.
- The endpoint list follows PRD §9 exactly. Additions are `/admin/departments`, `/admin/transcript-request-types`, `/admin/audit-logs`, `/admin/inquiries/{id}/assign`, `/admin/transcript-requests/{id}/assign`, `/inquiries/{id}/attachment`, `/documents` (official documents in force), and `/documents/{id}/chunks/{chunk_id}` (citation excerpt, any authenticated user, eligible documents only).

---

## 10. Testing Strategy

| Layer | Tooling | Covers |
|---|---|---|
| Backend unit | pytest | Chunker, validators, status rules, prompts, citations, providers, evaluation metrics |
| Backend integration | pytest with real PostgreSQL and pgvector (`db-test`), one database per test process | API flows, ingestion, retrieval, permissions |
| Security | `tests/security/` | Every endpoint × every role, CSRF, injection, malicious files, production settings |
| Frontend unit | Vitest and Testing Library | API client, forms, answers, navigation |
| End to end | Playwright and axe, `scripts/e2e.sh`, in an isolated Docker stack with the offline AI stand-in | The three PRD §11.7 journeys, every page on four screen sizes, accessibility, sessions |
| AI evaluation | `eval/` | Retrieval, citations, refusals; see [EVALUATION_REPORT.md](EVALUATION_REPORT.md) |
| Performance | `perf/` | API response times with 40,000 requests and 10,000 passages |

GitHub Actions runs everything except the AI evaluation and the performance measurement for each pull request (`.github/workflows/ci.yml`).

---

## 11. Deployment

```mermaid
flowchart TB
    U([Browser]) -- HTTPS --> G
    subgraph Host["One server, Docker Compose"]
        G["gateway<br/>nginx (development), Caddy (production)"]
        G -- "/api/*" --> B[backend<br/>FastAPI]
        G -- "everything else" --> F[frontend<br/>Next.js]
        W[worker<br/>document processing]
        B --> D[(db<br/>PostgreSQL + pgvector)]
        W --> D
        B --> V[(files)]
        W --> V
    end
    B -- questions --> AI[AI provider]
    W -- document text --> AI
    B -- password reset --> M[Mail server]
    V -. or .-> S3[(S3-compatible storage)]
```

- `docker-compose.yml` is the development setup, on `localhost:3000`.
- `docker-compose.prod.yml` is added on top for production: HTTPS with automatic certificates, no published database or backend port, production settings, and automatic restarts.
- `docker-compose.e2e.yml` is added for the end-to-end tests: a separate, disposable stack.

The backend applies database migrations when it starts. The gateway is the only entry point and passes on the real client address. The database can also be a managed PostgreSQL with pgvector, and files can live in S3-compatible storage (`STORAGE_PROVIDER=s3`).

---

## 12. Known Limitations

**Assistant**
- Its answer quality has not been measured with a real AI model yet ([evaluation report](EVALUATION_REPORT.md)).
- English only. Scanned or image-only PDFs can't be read.
- Section headings are recognized by pattern (for example "Article 5: ..."). Unusual layouts, tables, and multi-column pages may be extracted poorly, which is why a person reviews the text before approval.
- After switching the embedding model, documents must be reprocessed one by one.

**Scale**
- Built for one server. Rate limits are kept in the backend's memory, so running several backend processes would multiply them.
- Search terms with leading text (`LIKE '%...%'`) scan whole tables. That is fast at the measured size, but a much larger system would need text indexes.

**Product**
- Transcripts aren't generated, courses aren't registered, and no university system is connected (PRD §2.2).
- Notifications appear in the app only, checked once a minute. Email is used only for password recovery.
- Users can't change their own email address, and administrators can't change it for them.
- Closed requests can't be reopened.
- Accessibility was checked automatically, not with a screen reader.

Security limitations and accepted risks are in the [security report](SECURITY_REPORT.md).
