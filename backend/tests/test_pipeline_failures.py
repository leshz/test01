"""End-to-end failure-policy integration tests — design §5.2 (Phase 7, T-07.1).

Phase 3's `test_upload.py` already covers the pipeline service contract at
the unit/integration boundary (mocking `upload_to_s3` / `extract_invoice` as
imported into `apps.invoices.services.pipeline`). This module re-verifies
the SAME failure-policy guarantees strictly through the public HTTP contract
(`POST /api/upload` via the Django test client), with a focus on the
trickiest case Phase 3 did not exercise: the `IntegrityError` race condition
on the `file_hash` unique constraint (pre-check passes, `.create()` fails).

Failure policy under test (S3-first / persist-always / never-rollback):
  1. S3 failure        -> 502, no DB row, OpenAI never invoked
  2. OpenAI degraded   -> 201 with exact degraded message, row persisted with
                          all 4 extracted fields NULL, s3_key set (file kept)
  3. IntegrityError    -> 409 with exact duplicate message (race-condition path)
  4. Pre-check duplicate -> 409 with exact duplicate message, S3/OpenAI skipped

All boto3 / OpenAI calls are mocked — no real network calls or API costs.
"""
import json
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.utils import IntegrityError
from django.test import Client

from apps.invoices.models import Invoice
from apps.invoices.services.extraction import InvoiceExtraction
from apps.invoices.services.hashing import compute_sha256
from apps.invoices.services.pipeline import DEGRADED_MESSAGE, DUPLICATE_MESSAGE
from apps.invoices.services.storage import S3UploadError

UPLOAD_URL = '/api/upload'
PIPELINE = 'apps.invoices.services.pipeline'

NULL_EXTRACTION = InvoiceExtraction(
    invoice_date=None, total_amount=None, tax_amount=None, currency=None
)


def _authed_client():
    client = Client()
    response = client.post(
        '/api/login',
        data=json.dumps({'access_key': settings.ACCESS_KEY}),
        content_type='application/json',
    )
    assert response.status_code == 200
    return client


def _post_file(client, name='invoice.pdf', content=b'%PDF-1.4 integration test bytes', content_type='application/pdf'):
    upload = SimpleUploadedFile(name, content, content_type=content_type)
    return client.post(UPLOAD_URL, data={'file': upload})


# ---------------------------------------------------------------------------
# Scenario 1 — S3 failure: 502, no DB row, OpenAI never called
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3', side_effect=S3UploadError('simulated S3 outage'))
def test_s3_failure_returns_502_no_row_and_openai_never_called(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(client, name='s3-down.pdf')

    assert response.status_code == 502
    assert 'error' in response.json()
    assert Invoice.objects.count() == 0
    extract_mock.assert_not_called()


# ---------------------------------------------------------------------------
# Scenario 2 — S3 success + OpenAI failure/timeout: 201 degraded, row kept
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice', return_value=NULL_EXTRACTION)
@patch(f'{PIPELINE}.upload_to_s3', return_value='invoices/degraded-e2e.pdf')
def test_openai_timeout_returns_201_degraded_with_exact_message_and_persisted_row(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(client, name='unreadable-e2e.pdf')

    assert response.status_code == 201
    body = response.json()
    assert body['message'] == "Saved your file, but I couldn't read the details automatically."
    assert body['message'] == DEGRADED_MESSAGE

    invoice_data = body['invoice']
    assert invoice_data['invoice_date'] is None
    assert invoice_data['total_amount'] is None
    assert invoice_data['tax_amount'] is None
    assert invoice_data['currency'] is None

    assert Invoice.objects.count() == 1
    invoice = Invoice.objects.get()
    assert invoice.s3_key == 'invoices/degraded-e2e.pdf'
    assert invoice.invoice_date is None
    assert invoice.total_amount is None
    assert invoice.tax_amount is None
    assert invoice.currency is None

    s3_mock.assert_called_once()
    extract_mock.assert_called_once()


# ---------------------------------------------------------------------------
# Scenario 3 — IntegrityError race condition: pre-check passes, create() fails
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3', return_value='invoices/race-condition.pdf')
@patch(f'{PIPELINE}.check_duplicate', return_value=False)
@patch.object(Invoice.objects, 'create', side_effect=IntegrityError('duplicate key value violates unique constraint "invoices_invoice_file_hash_key"'))
def test_integrity_error_race_condition_returns_409_duplicate(create_mock, dup_mock, s3_mock, extract_mock):
    """Simulates a race: `.exists()` pre-check returns False (another request
    just won the race and inserted the same hash a moment later), so the
    pipeline proceeds through S3 + OpenAI, then `.create()` raises
    IntegrityError on the unique `file_hash` constraint. The pipeline must
    catch this and surface the SAME 409 duplicate contract as the early
    pre-check path (design §5.2 — the row created by the winning request is
    left untouched; never-rollback policy)."""
    client = _authed_client()
    response = _post_file(client, name='race-condition.pdf')

    assert response.status_code == 409
    assert response.json()['error'] == "This document has already been uploaded and processed."
    assert response.json()['error'] == DUPLICATE_MESSAGE

    # The pipeline attempted persistence (proceeded past the pre-check) but
    # no row from THIS request exists — IntegrityError prevented it.
    create_mock.assert_called_once()
    dup_mock.assert_called_once()


# ---------------------------------------------------------------------------
# Scenario 4 — sanity check: documented happy-path duplicate (pre-check)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3')
def test_precheck_duplicate_returns_409_and_skips_s3_and_openai(s3_mock, extract_mock):
    """Integration-level confirmation (through the view) of the documented
    duplicate contract: dedup short-circuits BEFORE any S3 or OpenAI cost is
    incurred. Phase 3's test_upload.py covers this at the same layer; kept
    here as the canonical failure-policy regression anchor for this module —
    slight redundancy across test modules is acceptable for a contract this
    central to the failure policy."""
    content = b'%PDF-1.4 e2e duplicate content'

    Invoice.objects.create(
        filename='already-uploaded-e2e.pdf',
        file_hash=compute_sha256(content),
        s3_key='invoices/existing-e2e.pdf',
    )

    client = _authed_client()
    response = _post_file(client, name='same-bytes-different-name.pdf', content=content)

    assert response.status_code == 409
    assert response.json()['error'] == "This document has already been uploaded and processed."
    assert response.json()['error'] == DUPLICATE_MESSAGE
    assert Invoice.objects.count() == 1

    s3_mock.assert_not_called()
    extract_mock.assert_not_called()
