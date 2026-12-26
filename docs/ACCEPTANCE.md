# Acceptance Checklist

The acceptance criteria of PRD §15, each with the automated test that proves it. Unless noted, paths are in `backend/tests`. "E2E" means the browser tests in `frontend/e2e`.

**Result: 40 of 42 criteria are met.** The other two depend on a real AI model, which needs an API key.

## Authentication

| Criterion | | Proof |
|---|---|---|
| Students can register | ✅ | `integration/test_auth.py`, E2E student journey |
| Users can log in and log out | ✅ | `integration/test_auth.py`, E2E student journey |
| Passwords are securely hashed | ✅ | `unit/test_security.py` (Argon2id) |
| Roles are enforced | ✅ | `security/test_access.py`: every endpoint × every role |
| Unauthorized access is blocked | ✅ | `security/test_access.py`, E2E `pages.spec.ts` |

## AI Assistant

| Criterion | | Proof |
|---|---|---|
| Students can ask natural-language questions | ✅ | `integration/test_assistant.py`, E2E student journey |
| The system retrieves approved university documents | ✅ | `integration/test_assistant.py`: unapproved, inactive, failed, and replaced documents are never used |
| Answers are grounded in retrieved evidence | ⏳ | An answer without a valid citation is never shown (tested). Whether a real model's sentences match the evidence is **not measured yet** |
| Citations are displayed | ✅ | E2E student journey |
| Citations link to actual source passages | ✅ | `unit/test_rag.py` and `integration/test_assistant.py`, E2E student journey |
| Unsupported questions are refused | ✅ | `integration/test_assistant.py`. The refusal rate with a real model is part of the evaluation |
| Conversation history works | ✅ | `integration/test_assistant.py` |
| Follow-up questions use conversation context | ✅ | `integration/test_assistant.py` |

## Document Management

| Criterion | | Proof |
|---|---|---|
| Administrators can upload PDFs and TXT files | ✅ | `integration/test_documents.py`, E2E administrator journey |
| Invalid files are rejected | ✅ | `integration/test_documents.py`, `security/test_attacks.py` |
| Documents are processed | ✅ | `integration/test_documents.py` |
| Chunks and embeddings are stored | ✅ | `integration/test_documents.py` |
| Processing failures are visible | ✅ | `integration/test_documents.py`: status, reason, and notification |
| Only approved active documents are retrieved | ✅ | `integration/test_documents.py`, E2E administrator journey |
| Documents can be deactivated and reprocessed | ✅ | `integration/test_documents.py` |

## Course Inquiries

| Criterion | | Proof |
|---|---|---|
| Students can submit inquiries | ✅ | `integration/test_request_workflows.py`, E2E student journey |
| Staff can review inquiries | ✅ | Same |
| Staff can respond | ✅ | Same |
| Staff can update statuses | ✅ | Same, and every possible status change in `unit/test_status_machine.py` |
| Students can track progress | ✅ | Same |
| Students cannot access other students' inquiries | ✅ | `integration/test_request_workflows.py` |

## Transcript Requests

| Criterion | | Proof |
|---|---|---|
| Students can submit transcript requests | ✅ | `integration/test_request_workflows.py`, E2E student journey |
| Staff can review requests | ✅ | Same |
| Staff can approve or reject requests | ✅ | `integration/test_request_workflows.py` |
| Students can track requests | ✅ | Same |
| Status changes are recorded | ✅ | Same |
| Students receive relevant notifications | ✅ | Same |

## Administration

| Criterion | | Proof |
|---|---|---|
| Administrators can manage users | ✅ | `integration/test_admin.py`, E2E account journey |
| Administrators can manage documents | ✅ | `integration/test_documents.py`, E2E administrator journey |
| Administrators can oversee requests | ✅ | `integration/test_request_workflows.py`, E2E account journey |
| Audit logs are available | ✅ | `integration/test_admin.py`, `integration/test_request_core.py` (they can't be changed) |
| Dashboard statistics are accurate | ✅ | `integration/test_dashboards.py` |

## Quality

| Criterion | | Proof |
|---|---|---|
| Unit, integration, and core end-to-end tests pass | ✅ | 405 backend, 35 frontend, and 11 end-to-end tests; GitHub Actions runs them for every pull request |
| AI evaluation results are documented | ⏳ | [Evaluation report](EVALUATION_REPORT.md): the method and an offline baseline. **The real assistant is not measured yet** |
| Security tests are documented | ✅ | [Security report](SECURITY_REPORT.md) |
| The application works on mobile and desktop | ✅ | E2E `pages.spec.ts`: every page at 360, 768, 1024, and 1440 px |
| Deployment instructions are available | ✅ | [README](../README.md#production-deployment) |
