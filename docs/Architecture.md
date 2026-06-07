# Architecture — Tax Tracker Agent MVP

## Overview

A single **monolith**: one Django backend (REST-ish JSON API), one React+Vite
frontend (SPA), one Postgres database (Supabase), one S3 bucket for original
files, and one external AI provider (OpenAI gpt-4o vision). No microservices,
no message queues, no async workers — every request is handled synchronously
within Django, end to end.

```
┌──────────┐   fetch (credentials: include)   ┌─────────────┐
│  React   │ ───────────────────────────────► │   Django    │
│ frontend │ ◄─────────────────────────────── │  (monolith) │
└──────────┘         JSON / file              └──────┬──────┘
                                                      │
                          ┌───────────────────────────┼───────────────────────────┐
                          │                           │                           │
                          ▼                           ▼                           ▼
                 SHA-256 (hashlib)            Amazon S3 (boto3)          gpt-4o vision (OpenAI)
                 dedup check                  original file stored       4-field structured
                 (invoices.file_hash)         under invoices/{hash}.ext  extraction (Pydantic)
                          │                           │                           │
                          └───────────────┬───────────┴───────────────┬───────────┘
                                           ▼                           ▼
                                  Supabase Postgres (Django ORM) ◄── persisted Invoice row
```

Request flow for an upload (the critical path):
`React → Django upload_view → SHA-256 → dedup check → S3 put → gpt-4o vision →
parse → Postgres insert → JSON response → React renders chat bubble`.

## Django App Breakdown

```
backend/
  config/
    settings/{base,dev,prod}.py
    urls.py                 — routes /api/ to access, invoices, chat apps
  apps/
    access/                 — auth: shared access-key login/logout/session
      views.py              — login_view, logout_view, session_view
      decorators.py         — require_auth (guards protected views)
      urls.py               — /api/login, /api/logout, /api/session
    invoices/               — upload pipeline + read-side services
      models.py             — Invoice
      services/
        hashing.py          — compute_sha256, check_duplicate
        storage.py          — upload_to_s3, S3UploadError
        extraction.py       — InvoiceExtraction (Pydantic), extract_invoice (gpt-4o)
        pipeline.py         — process_upload (9-step orchestrator), exceptions, PipelineResult
        listing.py          — list_invoices, dashboard_stats, export_csv
      views.py              — upload_view, export_view, dashboard_view
      urls.py               — /api/upload, /api/export, /api/dashboard
    chat/                   — deterministic command router (no LLM in routing)
      views.py              — chat_view (cmd = message.strip().upper())
      urls.py               — /api/chat
```

## The 9-Step Upload Pipeline (`services/pipeline.py: process_upload`)

Strict order — each step can short-circuit the rest:

1. **Validate** extension (`.pdf .png .jpg .jpeg`) and size (≤ `MAX_UPLOAD_MB`,
   default 25MB) → `ValidationError` (HTTP 400) on failure.
2. **Read bytes** from the uploaded file.
3. **Compute SHA-256** over the raw bytes (`hashing.compute_sha256`).
4. **Dedup check** against `invoices.file_hash` — *before* any S3 or OpenAI
   call → `DuplicateError` (HTTP 409), early exit, no cost incurred.
5. **S3 put** (`storage.upload_to_s3`) — original stored under a deterministic
   key `invoices/{sha256_hash}{ext}` → `StorageError` (HTTP 502) if this fails;
   no DB row is created and no OpenAI call is made.
6. **OpenAI extraction** (`extraction.extract_invoice`) — gpt-4o vision call;
   this function **never raises**: any timeout, API error, refusal, or
   non-`stop` `finish_reason` returns an all-`null` `InvoiceExtraction`
   (the *degraded* path).
7. **Parse / convert** the extraction result into `Decimal`/`date` values
   suitable for the model.
8. **Persist** — `Invoice.objects.create(...)` inside `transaction.atomic()`;
   an `IntegrityError` on `file_hash` (race condition between two concurrent
   identical uploads) is caught and converted to `DuplicateError` (HTTP 409).
9. **Return** a `PipelineResult` — success or degraded — which the view maps to
   the JSON response.

## Endpoints (7 total)

All routes are mounted under `/api/` (see `config/urls.py`).

| Method | Path | Auth | Request | Response (shape) |
|--------|------|------|---------|------------------|
| `POST` | `/api/login` | none | `{"access_key": "<string>"}` | `{"authenticated": true}` or 401 + error |
| `POST` | `/api/logout` | session | — | `{"authenticated": false}` |
| `GET` | `/api/session` | none | — | `{"authenticated": bool}` |
| `POST` | `/api/upload` | session (`@require_auth`) | multipart `FormData`, field `file` | success / duplicate / degraded / error JSON (see Agent.md) |
| `POST` | `/api/chat` | session (`@require_auth`) | `{"message": "<string>"}` | discriminated union `{type: table\|download\|help\|text, ...}` |
| `GET` | `/api/export` | session (`@require_auth`) | — | `text/csv` attachment (`invoices.csv`) |
| `GET` | `/api/dashboard` | session (`@require_auth`) | — | `{total_invoices, total_value, total_tax, recent_invoices: [...]}` |

## Session Model

- `SESSION_ENGINE = django.contrib.sessions.backends.signed_cookies` — **no**
  `django_session` table; the cookie itself carries a signed `authenticated`
  boolean flag, signed with Django's `SECRET_KEY`.
- Authentication is a **single static shared string** (`ACCESS_KEY` env var,
  e.g. generated once via `openssl rand -hex 32`). It is not rotated, not
  per-user, not a JWT — `hmac.compare_digest(candidate, ACCESS_KEY)` is the
  entire check (constant-time comparison to avoid timing attacks).
- `require_auth` decorator guards `upload`, `chat`, `export`, and `dashboard`
  views; unauthenticated requests get HTTP 401.

## CSRF — Intentionally Disabled (Tracked Debt)

`CsrfViewMiddleware` is **removed** from `MIDDLEWARE` in `config/settings/base.py`.
There is no `/api/csrf` endpoint, and the frontend never sends an
`X-CSRFToken` header (`services/api.ts` confirms: every request only sets
`credentials: 'include'`). This was a **user-approved MVP scope decision** —
not an oversight — to avoid building token bootstrap/exchange plumbing for a
single-user tool. `SESSION_COOKIE_SAMESITE = Lax` provides partial mitigation,
but the vector is not closed. **This is real technical debt that must be
resolved before any production or multi-user exposure** — see
`docs/Roadmap.md` for the two remediation options.

## Failure Policy — S3-First, Persist-Always

The pipeline is deliberately ordered so that **storage succeeds before AI is
attempted**, and a row is **always** written once the file is safely in S3
(extraction failure degrades the record, it never discards it):

| Failure point | Outcome | User-facing message |
|---------------|---------|---------------------|
| Duplicate hash (step 4) | No S3 put, no OpenAI call, no new row | `"This document has already been uploaded and processed."` |
| S3 put fails (step 5) | No DB row, no OpenAI call | generic upload-error message (HTTP 502) |
| OpenAI call fails / refuses / `finish_reason != "stop"` (step 6) | Row **is** persisted with all four fields `null` (S3 object kept) | `"Saved your file, but I couldn't read the details automatically."` |
| Successful extraction | Row persisted with extracted values | normal success confirmation |

This guarantees the user never loses an uploaded document: worst case, they
get a record they can manually edit later (re-extraction is a Roadmap item),
not a silent failure.

## Why Monolithic / Synchronous / No Queue

- **Single user, MVP scope** — the overhead of microservices, event buses, or
  background-job infrastructure (Celery/Redis) would slow delivery without a
  corresponding benefit at this scale.
- **Simplicity over scale** — one deployable unit is easier to reason about,
  test, and operate for a one-person tool.
- **Synchronous-timeout mitigation is configuration, not a new subsystem** —
  the upload path (S3 + gpt-4o vision) can take 10-60 seconds; this is handled
  by setting explicit timeouts at three layers (Gunicorn `--timeout 120`,
  Nginx `proxy_read_timeout 120s`, OpenAI client `timeout=60`) plus a frontend
  "processing" indicator that sets user expectations — see `docs/Deployment.md`.
- Async processing (Celery + Redis/queue) is explicitly deferred to
  post-MVP — see `docs/Roadmap.md`.
</content>
