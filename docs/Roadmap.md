# Roadmap — Tax Tracker Agent MVP

## MVP-Delivered Capabilities (9 groups — shipped)

1. **Auth** — single shared access-key login; signed-cookie sessions gating
   Chat and Dashboard.
2. **Upload + Dedup** — drag-and-drop/manual select; SHA-256 hash + DB-level
   UNIQUE check before any S3/AI cost.
3. **AI Extraction** — gpt-4o vision + Pydantic structured outputs, 4 fields
   only, with documented field-priority rules and a never-raises degraded path.
4. **Storage** — S3 (boto3) for originals, Supabase Postgres (Django ORM) for
   structured data.
5. **Chat / Commands** — deterministic router (`/LIST`, `/EXPORT`, `/HELP`,
   default-upload, fixed off-topic fallback).
6. **Dashboard** — live aggregates (count, sum value, sum tax, recent uploads).
7. **Export** — stdlib-`csv`-generated CSV attachment download.
8. **Frontend** — Login / Chat / Dashboard pages, React + Vite + TS, Context
   state, light minimalist responsive theme, zero TS/lint errors.
9. **Docs** — this seven-document English set.

---

## POST-MVP ROADMAP

### SECURITY DEBT (must fix before any production exposure)

CSRF protection is intentionally disabled for the MVP (`CsrfViewMiddleware`
removed from `MIDDLEWARE`, no `/api/csrf` endpoint, no token exchange). This
leaves a cross-site request forgery vector open under cookie-based sessions
(`SESSION_COOKIE_SAMESITE = Lax` provides only partial mitigation). Before any
production/multi-user exposure, do **one** of:

- **(a)** Re-enable `CsrfViewMiddleware` + restore `CSRF_COOKIE_*` settings +
  add a `/api/csrf` bootstrap endpoint + plumb `X-CSRFToken` through the
  frontend (`services/api.ts` and every mutating call); **or**
- **(b)** Migrate authentication to a **header-based Bearer token**
  (`Authorization` header), which makes CSRF non-applicable by design — this
  is the cleaner long-term direction for an all-API backend and avoids
  reintroducing cookie/CSRF coupling entirely.

### Other Future Items

- **Async processing (Celery + Redis/queue)** — if concurrency grows beyond a
  single user, move the upload pipeline (S3 + gpt-4o call) off the request
  thread to avoid timeout pressure on Gunicorn/Nginx.
- **Re-extraction of degraded rows** — invoices persisted with all-`null`
  fields (extraction failure) currently require manual editing; add a
  retry/re-extract action.
- **Presigned S3 download URLs** — allow users to view/download original
  documents directly from S3 without proxying through Django.
- **OCR cost-optimization hybrid path** — for text-only PDFs, run a cheap
  local text extraction first and route to a lower-cost model, reserving
  gpt-4o vision for image-based documents; revisit if volume/cost grows.
- **Multi-user support** — accounts, roles, per-user data isolation (a
  deliberate non-goal for this MVP).
- **Document deletion / reprocessing** — currently out of scope; would need
  S3 cleanup, DB cascade, and re-run-pipeline semantics.
- **IAM access-key rotation policy for `tax-tracker-mvp-app`** — the
  dedicated least-privilege IAM user and bucket-scoped policy are already in
  place (see `docs/Deployment.md`); add a periodic rotation schedule for its
  static credentials as routine hygiene.
</content>
