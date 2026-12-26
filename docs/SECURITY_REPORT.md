# Security Report

**Date:** 2026-12-25 · **Scope:** the application code and its Docker setup, tested by its developer. This is not an independent penetration test, and nothing has been deployed yet.

The tests named here are automated and run with the backend suite. The ones in `backend/tests/security` were added for this report.

## Summary

- Every endpoint was checked against every role, automatically. A new endpoint fails the tests until someone decides who may use it.
- The review found seven weaknesses. All are fixed (see [Findings](#findings)).
- No known vulnerabilities in the production dependencies (`pip-audit` and `pnpm audit`, 2026-12-25), and no keys or passwords found in the git history.
- **Not yet tested:** whether a real language model resists instructions hidden in documents.

## Authentication

| Test | Result |
|---|---|
| Passwords are stored as Argon2id hashes and never returned | Pass |
| Wrong password and unknown email get the same answer | Pass |
| Forged, altered, expired, and unsigned session tokens are rejected | Pass |
| A signed token that claims the administrator role gives no extra rights | Pass: the role always comes from the database |
| A stolen, already used refresh token ends every session from that sign-in | Pass |
| Password-reset links work once, expire, and don't reveal which accounts exist | Pass |
| Repeated sign-in, registration, reset, question, and submission attempts are limited | Pass |

## Authorization

| Test | Result |
|---|---|
| All endpoints × student, staff, staff with document permission, administrator, and anonymous | Pass |
| Opening another student's requests, attachments, conversations, or notifications by ID | Pass: "not found", so IDs can't be probed |
| Sending extra fields such as `role` when registering or editing a profile | Pass: rejected |
| Every changing endpoint without a CSRF token | Pass: rejected |
| Internal staff notes in anything a student receives | Pass: never present |
| Deactivated accounts | Pass: access ends with the next request |

To confirm the matrix works, a permission check was removed on purpose: the tests failed, as they should.

## Input and files

| Test | Result |
|---|---|
| SQL injection in search, filters, sign-in, and stored text | Pass: treated as text |
| HTML and scripts in requests and AI answers | Pass: shown as text; pages also have a content security policy |
| Wrong, fake, damaged, encrypted, empty, oversized, and duplicate documents | Pass: refused |
| A small PDF that unpacks to about 1.5 GB | Pass: refused in under a second, memory stayed below 400 MB |
| A PDF that keeps the parser busy | Pass: stopped after a time limit, in a separate process without access to secrets |
| Attachments that aren't really a PDF, PNG, or JPG | Pass: refused |
| File names with paths or line breaks | Pass: made harmless |

## Prompt injection

What protects the assistant, in order of importance:

1. **People approve documents** before the assistant can use them.
2. Document text is sent as marked data, and imitations of the markers are defused. Tested.
3. An answer without a valid citation is never shown, so a hijacked model can't freely say something unsupported. Tested with a simulated hijacked model.
4. Answers are displayed as plain text, the model can't perform any action, and it never receives names, IDs, or email addresses. Tested.

**Remaining risk:** if a malicious document is approved, its own text can be quoted with a correct citation. In the offline evaluation this happened once: the stand-in quoted planted text claiming that tuition is free. Reviewers must read the extracted text, which the approval page shows. How a real model reacts is measured by the `injection` cases in the [evaluation](EVALUATION_REPORT.md), which still need an API key.

## Findings

| # | Weakness | Severity | Fix |
|---|---|---|---|
| 1 | Password-reset email was sent before answering, so a slower reply revealed that an account exists | Medium | Sent after the response |
| 2 | A mail server failure returned an error only for existing accounts | Medium | Logged; the answer is always the same |
| 3 | The rate limiter never forgot old entries, so made-up emails could slowly fill the memory | Medium | Idle entries are removed |
| 4 | Production would start with the example `SECRET_KEY` from `.env.example` | High if deployed that way | Refused at startup |
| 5 | API documentation was public in production by default | Low | Off in production unless enabled |
| 6 | Pages had no content security policy | Low | Added |
| 7 | Overlapping session renewals from several tabs were taken for a stolen token and signed the user out | Low | Tabs take turns (2026-12-26) |

Fixed earlier, during development: per-user limits that treated everyone as one address, a crash on unusual client addresses, a password left in the sign-in page after use, and errors on text the database can't store.

## Accepted risks and limitations

- **Access lasts up to 15 minutes after sign-out** for someone who already copied the short-lived session cookie. Deactivating the account ends access at once.
- **Registration reveals whether an email or student ID is taken.** Students need that message; attempts are limited.
- **Someone can lock an account's sign-in for a minute at a time** by failing repeatedly with its email. The alternative is unlimited password guessing.
- **The content security policy allows inline scripts,** which Next.js needs for its prebuilt pages.
- **Rate limits are kept in memory,** so they apply per server process and reset on restart.
- **Uploads are received before permission is checked.** The gateway limits them to 25 MB.
- **There is no virus scan.** Attachments are stored and offered only as downloads.

## Before going live

- Serve the site over HTTPS, and set `ENVIRONMENT=production` with a new `SECRET_KEY` and database password. The Docker setup uses a simple default database password, reachable only from the same machine.
- Repeat the dependency audits regularly.
- Have someone other than the developer test the deployed system.
