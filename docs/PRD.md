# Product Requirements — Tax Tracker Agent MVP

## Problem

Manual invoice/tax bookkeeping is slow and error-prone: a person opens each PDF
or photo of an invoice, reads off the date, totals, tax, and currency, then
types the values into a spreadsheet by hand. This MVP replaces that drudgery
with a lightweight agent: the user uploads an invoice through a chat interface,
and the system extracts the four fields that matter for tax tracking, stores
the original document and the structured data, and exposes simple list/export/
dashboard views.

## User Persona

A **single user** with a shared access key (no accounts, no roles, no
multi-tenant concerns). This person uploads their own invoices/receipts and
wants a fast way to keep a running, exportable record for tax purposes —
without spreadsheet data entry.

## Success Criteria

- A user can log in with the shared access key and reach the Chat page.
- A user can drag-and-drop or select a PDF/PNG/JPG/JPEG invoice, and within
  ~15-30 seconds receive a confirmation that it was processed (or a clear
  degraded/duplicate/error message).
- The four key fields (date, total, tax, currency) are extracted automatically
  when present on the document; missing fields are stored as `null` rather than
  blocking the save.
- The user can list all processed invoices, export them as CSV, and see
  aggregate totals on a dashboard — all without leaving the chat-first UI.
- Re-uploading the same file is detected and rejected before any storage or AI
  cost is incurred.

## MVP Scope (9 capability groups)

1. **Auth** — single shared access-key login; Django signed-cookie sessions
   gate Chat and Dashboard.
2. **Upload + Dedup** — drag-and-drop or manual file select as the default chat
   action; SHA-256 hash computed and checked against `invoices.file_hash`
   (UNIQUE) before any S3 or OpenAI call.
3. **AI Extraction** — gpt-4o vision reads the PDF/image directly (no separate
   OCR layer); `client.beta.chat.completions.parse()` with a Pydantic schema
   guarantees structured JSON limited to four fields.
4. **Storage** — originals in Amazon S3 (boto3); structured data in Supabase
   Postgres via Django ORM.
5. **Chat / Commands** — deterministic router (no LLM in routing): default =
   upload, `/LIST`, `/EXPORT`, `/HELP`, anything else = fallback message.
6. **Dashboard** — total invoices, total invoice value, total tax value, recent
   uploads — all read live from Postgres.
7. **Export** — CSV generated with the stdlib `csv` module, served as an
   attachment download.
8. **Frontend** — three pages (Login, Chat, Dashboard) built with React + Vite
   + TypeScript, light/minimalist/responsive theme.
9. **Docs** — this set of seven English documents, kept aligned with the
   implementation.

## Out of Scope / Non-Goals

- User registration, username/password accounts, multi-user, roles or
  permissions.
- Public REST APIs for third-party integration.
- Document deletion or reprocessing.
- General-purpose AI conversation (the chat ONLY handles invoice operations —
  anything else gets the fixed fallback message).
- Advanced analytics, workflow automation, multi-tenant support.
- `/FILES` command (dropped — redundant with `/LIST` and the dashboard's
  "Recent uploads").
- Async/background processing (Celery, queues) — explicitly deferred
  post-MVP; processing is synchronous within a single HTTP request.
- Microservices, event-driven architecture — the system is one monolith.

## The Four Extracted Fields and Priority Rules

The AI extraction step returns **exactly four fields**, each `null` when not
identifiable on the document (a `null` field never blocks the save):

| Field | Priority order (first match wins) | Format |
|-------|------------------------------------|--------|
| `invoice_date` | "Invoice Date" → "Issue Date" → first valid date on the document → `null` | `YYYY-MM-DD` |
| `total_amount` | "Total" → "Grand Total" → "Amount Due" → `null` | number |
| `tax_amount` | "VAT" → "IVA" → "GST" → "Sales Tax" → "Tax" → `null` | number |
| `currency` | USD / COP / EUR / GBP / MXN (or other recognized ISO code) → `null` | string |

## Exact User-Facing Strings (locked, must match implementation verbatim)

| Situation | Exact string |
|-----------|--------------|
| Duplicate file detected | `This document has already been uploaded and processed.` |
| Extraction degraded (file saved, fields could not be read) | `Saved your file, but I couldn't read the details automatically.` |
| Off-topic / unrecognized chat input | `This assistant only supports invoice management operations.` |
| Login failure | `Invalid access key. Please try again.` |
| Upload-in-progress indicator | `Processing your invoice, this may take 15–30 seconds…` |

## Non-Functional Constraints

- Synchronous request processing — no background jobs, no queues.
- Monolithic architecture — one Django backend, one React frontend, one
  Postgres database.
- Timeouts configured at three layers: Gunicorn, Nginx, OpenAI client.
- All documentation written in English.
</content>
