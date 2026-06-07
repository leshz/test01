"""OpenAI gpt-4o vision extraction service.

Per design §2.5:
- Documents are delivered base64-inline (NOT via the Files API).
- `client.beta.chat.completions.parse()` enforces the `InvoiceExtraction`
  Pydantic schema — no free text is accepted.
- Model is hard-locked to `gpt-4o` (gpt-4o-mini cannot read PDFs via vision).
- Only `finish_reason == "stop"` guarantees schema compliance; "length" or a
  refusal are treated as degraded extraction (S5.2 failure-handling policy) —
  this function NEVER raises for those cases, it returns an all-null
  `InvoiceExtraction` so the pipeline can persist a degraded record.
"""
import base64
import logging
from typing import Optional

from django.conf import settings
from openai import OpenAI
from pydantic import BaseModel

logger = logging.getLogger(__name__)

EXTRACTION_TIMEOUT_SECONDS = 60

SYSTEM_PROMPT = (
    "You are an invoice data extraction assistant. You will be given an "
    "image or PDF of an invoice or receipt. Extract exactly four fields and "
    "return them according to the provided schema. Do not guess or fabricate "
    "any value — if a field is not clearly present on the document, return "
    "null for that field.\n\n"
    "Field extraction priorities (apply in order, stop at the first match):\n"
    "1. invoice_date: look for a label \"Invoice Date\" first, then \"Issue "
    "Date\", then the first valid date present on the document. Format the "
    "result strictly as YYYY-MM-DD. If no valid date can be identified, "
    "return null.\n"
    "2. total_amount: look for \"Total\", \"Grand Total\", or \"Amount Due\" "
    "(in that priority order). If none is present, return null.\n"
    "3. tax_amount: look for \"VAT\", \"IVA\", \"GST\", \"Sales Tax\", or "
    "\"Tax\" (in that priority order). If none is present, return null.\n"
    "4. currency: identify the currency code, prioritizing USD, COP, EUR, "
    "GBP, MXN if present; otherwise use the recognized ISO code shown on the "
    "document. If no currency can be identified, return null.\n\n"
    "If a field is not present, return null. Never guess or fabricate a "
    "value."
)

USER_PROMPT = (
    "Extract the invoice_date, total_amount, tax_amount and currency from "
    "the attached document, following the field priorities and null rules "
    "described in the system prompt."
)

_PDF_CONTENT_TYPES = {'application/pdf'}
_IMAGE_CONTENT_TYPES = {'image/png', 'image/jpeg', 'image/jpg'}


class InvoiceExtraction(BaseModel):
    invoice_date: Optional[str]
    total_amount: Optional[float]
    tax_amount: Optional[float]
    currency: Optional[str]


def _degraded() -> InvoiceExtraction:
    """All-null result — used whenever extraction cannot be trusted."""
    return InvoiceExtraction(
        invoice_date=None, total_amount=None, tax_amount=None, currency=None
    )


def _build_document_block(file_bytes: bytes, filename: str, content_type: str) -> dict:
    encoded = base64.b64encode(file_bytes).decode('ascii')

    if content_type in _PDF_CONTENT_TYPES:
        return {
            'type': 'file',
            'file': {
                'filename': filename,
                'file_data': f"data:application/pdf;base64,{encoded}",
            },
        }

    return {
        'type': 'image_url',
        'image_url': {'url': f"data:{content_type};base64,{encoded}"},
    }


def extract_invoice(
    file_bytes: bytes,
    ext: str,
    content_type: str,
    filename: str = 'document',
) -> InvoiceExtraction:
    """Run gpt-4o vision extraction; never raises — returns degraded result on failure.

    This is the designated degraded path: any timeout, API error, non-"stop"
    finish_reason, or refusal results in an all-null InvoiceExtraction so the
    pipeline can still persist the Invoice row (S3 object is kept).
    """
    try:
        client = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=EXTRACTION_TIMEOUT_SECONDS)
        document_block = _build_document_block(file_bytes, filename, content_type)

        completion = client.beta.chat.completions.parse(
            model='gpt-4o',
            messages=[
                {'role': 'system', 'content': SYSTEM_PROMPT},
                {
                    'role': 'user',
                    'content': [
                        {'type': 'text', 'text': USER_PROMPT},
                        document_block,
                    ],
                },
            ],
            response_format=InvoiceExtraction,
            timeout=EXTRACTION_TIMEOUT_SECONDS,
        )
    except Exception:
        logger.exception("OpenAI extraction failed — returning degraded result")
        return _degraded()

    choice = completion.choices[0]

    refusal = getattr(choice.message, 'refusal', None)
    if refusal:
        logger.warning("OpenAI refused extraction: %s", refusal)
        return _degraded()

    if choice.finish_reason != 'stop':
        logger.warning(
            "OpenAI finish_reason=%s — treating as degraded extraction",
            choice.finish_reason,
        )
        return _degraded()

    parsed = choice.message.parsed
    if parsed is None:
        return _degraded()

    return parsed
