# Database — Tax Tracker Agent MVP

## Engine

Supabase-hosted **Postgres**, accessed via the Django ORM (no raw SQL in
application code beyond migrations). There is no caching layer — dashboard and
list reads hit Postgres directly on every request.

## `invoices` Table Schema

Defined in `backend/apps/invoices/models.py` (`Invoice` model), migration at
`backend/apps/invoices/migrations/0001_initial.py`.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | `BigAutoField` | primary key |
| `invoice_date` | `DateField` | nullable |
| `total_amount` | `DecimalField(max_digits=14, decimal_places=2)` | nullable — **`Decimal`, not `float`**, to avoid binary floating-point rounding on monetary values |
| `tax_amount` | `DecimalField(max_digits=14, decimal_places=2)` | nullable |
| `currency` | `CharField(max_length=3)` | nullable |
| `filename` | `CharField(max_length=255)` | required |
| `file_hash` | `CharField(max_length=64)` | **`unique=True`, indexed** — SHA-256 hex digest, UNIQUE enforced at the DB level (verified via `pg_indexes`: `invoices_invoice_file_hash_key` is a `CREATE UNIQUE INDEX ... USING btree (file_hash)`) |
| `s3_key` | `CharField(max_length=512)` | required — deterministic key `invoices/{file_hash}{ext}` |
| `created_at` | `DateTimeField(auto_now_add=True)` | indexed |

`Meta.ordering = ["-created_at"]` — all default queries return newest-first.
Explicit `models.Index` entries exist on `file_hash` and `created_at` (in
addition to the implicit unique index on `file_hash`).

## Migration

Location: `backend/apps/invoices/migrations/0001_initial.py`.

Run with:

```bash
cd backend
source venv/bin/activate
DJANGO_SETTINGS_MODULE=config.settings.dev python manage.py migrate
```

This creates the `invoices_invoice` table (Django's `app_model` naming
convention) with the UNIQUE constraint and both indexes — confirmed against
the live Supabase instance.

## Real Connection Setup — Supabase Session Pooler (NOT the original "direct" plan)

The original design specified a **non-pooled direct connection** (port 5432,
host `db.<project_ref>.supabase.co`). **In practice this host is IPv6-only**,
and this development network has no IPv6 route — `manage.py migrate` could not
reach it. The team switched to the **Session Pooler**, which is what is
actually configured and **confirmed working end-to-end** (migration applied,
table created, UNIQUE index verified via `pg_indexes`, queries running).

```
DATABASE_URL=postgresql://postgres.<project_ref>:[PASSWORD]@aws-1-us-west-2.pooler.supabase.com:5432/postgres?sslmode=require
```

Key facts about the three Supabase connection options (for anyone debugging
connectivity in a different environment):

| Option | Host pattern | Port | IP stack | Django/ORM compatible? |
|--------|--------------|------|----------|------------------------|
| Direct Connection | `db.<ref>.supabase.co` | 5432 | **IPv6-only** | Yes, but unreachable without an IPv6 route (root cause of the original blocker) |
| **Session Pooler (in use)** | `aws-X-<region>.pooler.supabase.com`, user `postgres.<project_ref>` | 5432 | IPv4 dual-stack | **Yes** — PgBouncer *session* mode keeps a 1:1 client↔Postgres mapping for the session's lifetime, so prepared statements and Django migrations work correctly |
| Transaction Pooler | same pooler host | **6543** | IPv4 dual-stack | **No** — PgBouncer *transaction* mode breaks prepared statements / `SET LOCAL` / advisory locks; Django ORM and migrations fail against it |

**Why Session Pooler and not Transaction Pooler**: the Transaction Pooler
(port 6543) reuses a Postgres connection across multiple client transactions,
which is incompatible with Django's use of prepared statements and
migration-time session state. The Session Pooler (port 5432, same hostname
family) dedicates one Postgres connection per client session — functionally
equivalent to a direct connection from the ORM's point of view, while also
being reachable over IPv4. This is the configuration actually deployed.

**Verifying you're really on Postgres (not an accidental SQLite fallback)**:

```python
from django.db import connection
connection.settings_dict['ENGINE']  # must be 'django.db.backends.postgresql'
connection.settings_dict['HOST']    # must contain 'pooler.supabase.com'
```

## Running Migrations

```bash
cd backend
source venv/bin/activate
DJANGO_SETTINGS_MODULE=config.settings.dev python manage.py migrate
```

`DJANGO_SETTINGS_MODULE` selects the settings module (`config.settings.dev`
loads `.env` via `python-dotenv` *before* importing `base.py` — see
`config/settings/dev.py`; getting this load order wrong silently falls back to
default/SQLite settings, which was an early gotcha during setup).

## `DATABASE_URL` Format Actually Used

```
postgresql://postgres.<project_ref>:[PASSWORD]@<pooler-host>:5432/postgres?sslmode=require
```

Where `<pooler-host>` is the regional Session Pooler hostname shown on the
Supabase dashboard's "Session pooler" tab (e.g.
`aws-1-us-west-2.pooler.supabase.com`), and the username is
`postgres.<project_ref>` (note the dot — this differs from the plain
`postgres` user used by the Direct Connection).
</content>
