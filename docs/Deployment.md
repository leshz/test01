# Deployment — Tax Tracker Agent MVP

## Environment Variables

All backend variables are read in `config/settings/base.py` /
`config/settings/dev.py` (loaded via `python-dotenv` from `backend/.env`).
Frontend variables are read by Vite from `frontend/.env.local`.

| Variable | Purpose | Notes |
|----------|---------|-------|
| `ACCESS_KEY` | Shared login secret | Static string, e.g. generated once via `openssl rand -hex 32`; checked with `hmac.compare_digest` |
| `SECRET_KEY` | Django signing key | Signs the session cookie (`SESSION_ENGINE = signed_cookies`) |
| `OPENAI_API_KEY` | OpenAI auth | Used only by `extraction.py` (gpt-4o vision) |
| `AWS_ACCESS_KEY_ID` | S3 auth | Static long-lived key for the dedicated `tax-tracker-mvp-app` IAM user (see below) |
| `AWS_SECRET_ACCESS_KEY` | S3 auth | Paired secret for the same IAM user |
| `AWS_S3_REGION_NAME` | S3 region | `us-east-1` |
| `AWS_STORAGE_BUCKET_NAME` | S3 bucket | `tax-tracker-mvp-invoices-008242fb` |
| `DATABASE_URL` | Postgres DSN | **Session Pooler** format — see below |
| `MAX_UPLOAD_MB` | Upload size limit | Default `25` |
| `DJANGO_SETTINGS_MODULE` | Settings module selector | `config.settings.dev` (local) / `config.settings.prod` (deploy) |
| `ALLOWED_HOSTS` | Django host allowlist | comma-separated list of deployed hostnames |
| `CORS_ALLOWED_ORIGINS` | CORS allowlist | comma-separated list of frontend origins |
| `VITE_API_BASE_URL` | Frontend → backend base URL | set in `frontend/.env.local`; fallback `http://localhost:8000` if unset |

## Backend Process — Gunicorn

Configuration lives in `backend/gunicorn.conf.py` (also referenced by
`backend/Procfile` for platforms that read it, e.g. Railway/Heroku):

```python
bind = "0.0.0.0:8000"
workers = 2
threads = 2
timeout = 120  # seconds — covers worst-case OpenAI (60s) + S3 + overhead
graceful_timeout = 30
keepalive = 5
```

Run with either:

```bash
gunicorn config.wsgi:application -c gunicorn.conf.py
# or, equivalently, ad-hoc:
gunicorn config.wsgi:application --timeout 120 --bind 0.0.0.0:8000
```

`timeout = 120` accommodates the synchronous upload path (S3 put + gpt-4o
vision call can take 10-60 seconds combined) — it MUST exceed the OpenAI
client timeout (60s) plus S3 latency and request overhead.

## Reverse Proxy — Nginx

```nginx
location /api/ {
    proxy_pass         http://127.0.0.1:8000;
    proxy_read_timeout 120s;
    proxy_send_timeout 120s;
    client_max_body_size 30m;
}
```

- `proxy_read_timeout 120s` matches the Gunicorn worker timeout — without it,
  Nginx would close the connection on a slow extraction before Gunicorn
  finishes.
- `proxy_send_timeout 120s` covers the symmetric case (large multipart upload
  bodies being streamed to the upstream) so Nginx doesn't time out while
  forwarding a large file to Gunicorn before the read phase even begins.
- `client_max_body_size 30m` must exceed `MAX_UPLOAD_MB` (25MB) to leave
  headroom for multipart overhead; otherwise Nginx rejects the upload before
  Django's own size check ever runs.

## OpenAI Client Timeout

`extraction.py` instantiates the client with an explicit timeout:

```python
client = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=EXTRACTION_TIMEOUT_SECONDS)  # = 60
```

Both the client constructor and the `.parse()` call pass `timeout=60`. This is
one of the three explicitly-configured timeout layers (Gunicorn, Nginx,
OpenAI) required by spec REQ-10 / SC-10.2.

## Database — Supabase Session Pooler (the connection actually in use)

The original design assumed a non-pooled **Direct Connection**
(`db.<ref>.supabase.co:5432`). That host turned out to be **IPv6-only**, and
this deployment network has no IPv6 route — migrations could not connect. The
team switched to the **Session Pooler**, which is IPv4-reachable and confirmed
working end-to-end (`manage.py migrate` ran clean, created `invoices_invoice`
with its UNIQUE index on `file_hash`, verified via `pg_indexes`):

```
DATABASE_URL=postgresql://postgres.<project_ref>:[PASSWORD]@aws-1-us-west-2.pooler.supabase.com:5432/postgres?sslmode=require
```

**Important — do not use the Transaction Pooler (port 6543)**: it runs
PgBouncer in transaction mode, which breaks Django's prepared statements and
migration session state. The Session Pooler (port 5432, same `*.pooler.
supabase.com` host family, PgBouncer *session* mode — one Postgres connection
per client session) is the correct choice for Django and is what's deployed.
Full connection-option comparison lives in `docs/Database.md`.

## AWS — IAM Setup Actually Used (applied security practice, not pending debt)

During implementation, the team discovered the local AWS CLI used temporary
SSO/`login_session` credentials (no static access/secret keys to extract via
`aws configure get`). Rather than working around that, a **dedicated IAM
user** was created specifically for this app, with long-lived static
credentials and a minimal scoped policy — this is the configuration in
production use:

| Item | Value |
|------|-------|
| IAM user | `tax-tracker-mvp-app` (`arn:aws:iam::500784321616:user/tax-tracker-mvp-app`) |
| Bucket | `tax-tracker-mvp-invoices-008242fb` (region `us-east-1`) |
| Bucket config | private, SSE-S3/AES256 encryption, full block-public-access, no versioning (object keys are deterministic per `file_hash`, so versioning adds no value) |
| Inline policy | `TaxTrackerInvoiceBucketAccess` — **only** `s3:PutObject`, `s3:GetObject`, `s3:HeadObject`, `s3:ListBucket`, scoped to `arn:aws:s3:::tax-tracker-mvp-invoices-008242fb` and its contents — verified to be the *only* policy attached (true least-privilege) |

This resolves, as a side effect of normal implementation work, the original
risk of "using root credentials to provision app resources" — the app now
runs under its own minimally-privileged identity, fully separated from the
account root. Static credentials were generated once, handed to the user for
`backend/.env`, and any temporary files containing the secret were deleted
from disk immediately after use.

## Backend Setup (local)

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
DJANGO_SETTINGS_MODULE=config.settings.dev python manage.py migrate
DJANGO_SETTINGS_MODULE=config.settings.dev python manage.py runserver
```

## Frontend Setup (local)

```bash
cd frontend
npm install
# create frontend/.env.local with: VITE_API_BASE_URL=http://localhost:8000
npm run dev      # local development server
npm run build    # production build (tsc -b && vite build)
```
</content>
