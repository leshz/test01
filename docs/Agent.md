# Agent — Chat Router & AI Extraction

The "agent" in Tax Tracker is really two distinct, deliberately separated
pieces:

1. A **deterministic command router** (no LLM — pure string matching) that
   decides what a chat message *means*.
2. A single, isolated **AI extraction step** (the *only* place an LLM is
   called) that reads structured fields off an uploaded invoice.

Keeping these separate is a design constraint: the chat never lets an LLM
decide control flow, which keeps behavior predictable, testable, and free of
prompt-injection-via-routing concerns.

## 1. The Chat Command Router (`apps/chat/views.py: chat_view`)

**Routing is pure Python string matching — `cmd = message.strip().upper()`.
No LLM call is ever made to decide which command to invoke.**

```python
cmd = message.strip().upper()

if cmd == '/LIST':    ...
if cmd == '/EXPORT':  ...
if cmd == '/HELP':    ...
# anything else (including plain file-upload triggers, handled by upload_view):
return {'type': 'text', 'text': OFF_TOPIC_MESSAGE}
```

This makes matching **case-insensitive** by construction (`/list` ==
`/LIST`), satisfies SC-6.5, and guarantees `/FILES` (explicitly dropped from
scope) and any free text fall through to the same fixed fallback message —
satisfying SC-6.4 and SC-6.3 with one code path.

### Command Table

| Input | Handler | Response `type` |
|-------|---------|-----------------|
| *(file upload — default action)* | `upload_view` → 9-step pipeline | success / duplicate / degraded / error |
| `/LIST` (case-insensitive) | list all invoices | `table` |
| `/EXPORT` (case-insensitive) | CSV download descriptor | `download` |
| `/HELP` (case-insensitive) | static command list | `help` |
| anything else | fixed off-topic fallback | `text` |

### The 4 Response Type Shapes (JSON, returned by `POST /api/chat`)

```jsonc
// /LIST
{
  "type": "table",
  "columns": ["Date", "Total", "Tax", "Currency", "Filename"],
  "rows": [
    ["2024-03-15", "1250.00", "200.00", "USD", "invoice-march.pdf"],
    ["", "", "", "", "scan-002.png"]   // null fields → empty strings
  ]
}

// /EXPORT
{
  "type": "download",
  "url": "/api/export",
  "filename": "invoices.csv"
}

// /HELP
{
  "type": "help",
  "text": "Available commands:\n- Upload a file (PDF, PNG, JPG, JPEG) to process an invoice\n- /LIST — view processed invoices\n- /EXPORT — download a CSV of all invoices\n- /HELP — show this message"
}

// off-topic / unrecognized
{
  "type": "text",
  "text": "This assistant only supports invoice management operations."
}
```

The frontend's `ChatResponse` TypeScript type (`frontend/src/types/invoice.ts`)
mirrors this exactly as a discriminated union on `type`, so rendering is a
simple switch with no guesswork.

### Off-Topic Fallback — Exact String (locked)

```
This assistant only supports invoice management operations.
```

Defined once as `OFF_TOPIC_MESSAGE` in `apps/chat/views.py` and reused
verbatim — never re-typed or paraphrased, to guarantee SC-6.3/SC-6.4 pass byte
for byte.

## 2. AI Extraction — The Only LLM Call (`apps/invoices/services/extraction.py`)

This is the **single place in the entire system** where an LLM is invoked.
Everything else (routing, listing, export, dashboard aggregation) is plain
deterministic Python/SQL.

### `InvoiceExtraction` Pydantic Schema

```python
class InvoiceExtraction(BaseModel):
    invoice_date: Optional[str]
    total_amount: Optional[float]
    tax_amount: Optional[float]
    currency: Optional[str]
```

Exactly four fields, each optional. This schema is passed directly as
`response_format` to `client.beta.chat.completions.parse()`, which guarantees
the model's JSON output validates against it — no free text is possible.

### How the Call Is Made

- **Model**: `gpt-4o` (hard-locked — `gpt-4o-mini` cannot read PDFs via vision;
  this is a deliberate model-lock-in documented as a known risk).
- **Document delivery**: **base64-inline**, not the OpenAI Files API. PDFs are
  sent as a `{'type': 'file', 'file': {'filename', 'file_data': 'data:application/pdf;base64,<...>'}}`
  block; images as `{'type': 'image_url', 'image_url': {'url': 'data:<mime>;base64,<...>'}}`.
- **Structured outputs**: `client.beta.chat.completions.parse(model='gpt-4o',
  response_format=InvoiceExtraction, timeout=60, ...)`.
- **`finish_reason` check**: only `finish_reason == "stop"` guarantees full
  schema compliance. `"length"`, a refusal (`choice.message.refusal`), any
  exception, or a `None` parsed result are all treated identically — as a
  **degraded extraction** — and the function returns an all-`null`
  `InvoiceExtraction` instead of raising. `extract_invoice` is documented to
  **never raise**, by design, so the pipeline can always persist a record.

### Field-Priority Rules (encoded in the system prompt, SYSTEM_PROMPT)

Applied in order, first match wins, `null` if nothing matches:

| Field | Priority chain | Output format |
|-------|----------------|---------------|
| `invoice_date` | "Invoice Date" → "Issue Date" → first valid date on document → `null` | `YYYY-MM-DD` |
| `total_amount` | "Total" → "Grand Total" → "Amount Due" → `null` | number |
| `tax_amount` | "VAT" → "IVA" → "GST" → "Sales Tax" → "Tax" → `null` | number |
| `currency` | USD / COP / EUR / GBP / MXN → other recognized ISO code → `null` | string |

The prompt explicitly instructs the model: *"Do not guess or fabricate any
value — if a field is not clearly present on the document, return null for
that field."*

### Degraded-Extraction Message and Policy (locked)

When extraction is degraded (timeout, API error, refusal, non-`stop`
`finish_reason`, or unparseable result), the pipeline still **persists the
row** (the file is already safely in S3) with all four fields `null`, and
returns:

```
Saved your file, but I couldn't read the details automatically.
```

This is `DEGRADED_MESSAGE` in `apps/invoices/services/pipeline.py` — the user
never loses the document; they get a record they could later edit manually
(automatic re-extraction is a Roadmap item, not in MVP scope).
</content>
