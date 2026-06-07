"""Upload pipeline orchestrator — design §2.4 (9 steps) and §5.2 (failure policy).

Pipeline order:
  1. validate extension + size                     -> ValidationError (400)
  2. read bytes
  3. compute SHA-256
  4. dedup check FIRST (before S3 / OpenAI)         -> DuplicateError (409), early exit
  5. S3 put                                         -> StorageError (502), no DB row, no OpenAI
  6. OpenAI extract (never raises — degraded path on failure)
  7. parse / convert extraction to Decimal
  8. Invoice.objects.create() inside transaction.atomic()
     IntegrityError on file_hash (race condition)   -> DuplicateError (409)
  9. return success or degraded result

Design choice (documented per task instructions): we model outcomes with
small custom exceptions for the "stop the pipeline" cases (validation,
duplicate, storage failure) and a `PipelineResult` dataclass for the
"pipeline completed" cases (success / degraded). This keeps the view's
mapping to HTTP responses a simple try/except + result-object switch,
without overloading exceptions for control flow that isn't exceptional
(a degraded extraction is still a 201).
"""
import os
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Optional

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.invoices.models import Invoice
from apps.invoices.services.extraction import InvoiceExtraction, extract_invoice
from apps.invoices.services.hashing import check_duplicate, compute_sha256
from apps.invoices.services.storage import S3UploadError, upload_to_s3

DUPLICATE_MESSAGE = "This document has already been uploaded and processed."
DEGRADED_MESSAGE = (
    "Saved your file, but I couldn't read the details automatically."
)

_EXT_CONTENT_TYPES = {
    '.pdf': 'application/pdf',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
}

ACCEPTED_EXTENSIONS = tuple(_EXT_CONTENT_TYPES.keys())


class PipelineError(Exception):
    """Base class for pipeline-stopping conditions."""


class ValidationError(PipelineError):
    """Bad file type or oversize upload — maps to HTTP 400."""


class DuplicateError(PipelineError):
    """file_hash already exists — maps to HTTP 409 with the exact message."""

    def __init__(self, message: str = DUPLICATE_MESSAGE):
        super().__init__(message)
        self.message = message


class StorageError(PipelineError):
    """S3 put failed — maps to HTTP 502. No DB row, no OpenAI call."""


@dataclass
class PipelineResult:
    """Outcome of a completed pipeline run (success or degraded)."""

    invoice: Invoice
    degraded: bool
    message: Optional[str] = None


def _validate(uploaded_file) -> tuple[str, str]:
    """Validate extension and size. Returns (ext, content_type) or raises ValidationError."""
    filename = uploaded_file.name or ''
    _, ext = os.path.splitext(filename)
    ext = ext.lower()

    content_type = _EXT_CONTENT_TYPES.get(ext)
    if content_type is None:
        raise ValidationError(
            "Unsupported file type. Only PDF, PNG, JPG and JPEG files are accepted."
        )

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise ValidationError(
            f"File is too large. Maximum allowed size is {settings.MAX_UPLOAD_MB} MB."
        )

    return ext, content_type


def _to_date(value: Optional[str]) -> Optional[date]:
    """Parse a YYYY-MM-DD string into a date; return None on null/invalid input.

    The Invoice model stores `invoice_date` as a DateField — assigning a raw
    string keeps the in-memory instance holding a `str`, which breaks any
    code (e.g. the view serializer) expecting a `date`. We normalize here so
    `Invoice.objects.create()` always receives a real `date` or `None`.
    """
    if not value:
        return None
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None


def _to_decimal(value) -> Optional[Decimal]:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError):
        return None


def process_upload(uploaded_file) -> PipelineResult:
    """Run the full 9-step upload pipeline.

    Raises:
        ValidationError: bad type or oversize        -> view maps to 400
        DuplicateError:  file_hash already exists     -> view maps to 409
        StorageError:    S3 put failed                -> view maps to 502

    Returns:
        PipelineResult: success (degraded=False) or degraded (degraded=True);
        both map to HTTP 201 in the view.
    """
    # 1. validate extension + size
    ext, content_type = _validate(uploaded_file)

    # 2. read bytes
    file_bytes = uploaded_file.read()

    # 3. compute SHA-256
    file_hash = compute_sha256(file_bytes)

    # 4. dedup check FIRST — early exit, no S3/OpenAI cost incurred
    if check_duplicate(file_hash):
        raise DuplicateError()

    # 5. S3 put — fail -> 502, no DB row, no OpenAI call
    try:
        s3_key = upload_to_s3(
            file_bytes=file_bytes,
            filename=uploaded_file.name,
            file_hash=file_hash,
            ext=ext,
            content_type=content_type,
        )
    except S3UploadError as exc:
        raise StorageError(str(exc)) from exc

    # 6. OpenAI extract — never raises; returns all-null InvoiceExtraction on
    #    timeout / length / refusal / API error (degraded path, S3 object kept)
    extraction: InvoiceExtraction = extract_invoice(
        file_bytes=file_bytes,
        ext=ext,
        content_type=content_type,
        filename=uploaded_file.name,
    )

    degraded = (
        extraction.invoice_date is None
        and extraction.total_amount is None
        and extraction.tax_amount is None
        and extraction.currency is None
    )

    # 7. parse / convert extraction values
    invoice_date = _to_date(extraction.invoice_date)
    total_amount = _to_decimal(extraction.total_amount)
    tax_amount = _to_decimal(extraction.tax_amount)
    currency = extraction.currency or None

    # 8. persist Invoice row inside a transaction; IntegrityError -> 409 (race)
    try:
        with transaction.atomic():
            invoice = Invoice.objects.create(
                invoice_date=invoice_date,
                total_amount=total_amount,
                tax_amount=tax_amount,
                currency=currency,
                filename=uploaded_file.name,
                file_hash=file_hash,
                s3_key=s3_key,
            )
    except IntegrityError as exc:
        raise DuplicateError() from exc

    # 9. return result — view maps to 201 (success or degraded message)
    if degraded:
        return PipelineResult(invoice=invoice, degraded=True, message=DEGRADED_MESSAGE)

    return PipelineResult(invoice=invoice, degraded=False, message=None)
