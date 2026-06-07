"""Upload pipeline tests — REQ-2, REQ-3, REQ-4, REQ-5 (Phase 3, T-03.7).

All boto3 / OpenAI calls are mocked via `unittest.mock.patch` — no real
network calls or API costs. Mocks patch the service-level functions as
imported into `apps.invoices.services.pipeline` (`upload_to_s3` and
`extract_invoice`), which is the boundary the pipeline calls through.
"""
import json
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from apps.invoices.models import Invoice
from apps.invoices.services.extraction import InvoiceExtraction
from apps.invoices.services.hashing import compute_sha256
from apps.invoices.services.pipeline import DEGRADED_MESSAGE, DUPLICATE_MESSAGE
from apps.invoices.services.storage import S3UploadError

UPLOAD_URL = '/api/upload'
PIPELINE = 'apps.invoices.services.pipeline'


def _authed_client():
    client = Client()
    response = client.post(
        '/api/login',
        data=json.dumps({'access_key': settings.ACCESS_KEY}),
        content_type='application/json',
    )
    assert response.status_code == 200
    return client


def _post_file(client, name='invoice.pdf', content=b'%PDF-1.4 fake pdf content', content_type='application/pdf'):
    upload = SimpleUploadedFile(name, content, content_type=content_type)
    return client.post(UPLOAD_URL, data={'file': upload})


FULL_EXTRACTION = InvoiceExtraction(
    invoice_date='2024-03-15',
    total_amount=1250.00,
    tax_amount=200.00,
    currency='USD',
)

NULL_EXTRACTION = InvoiceExtraction(
    invoice_date=None, total_amount=None, tax_amount=None, currency=None
)


# ---------------------------------------------------------------------------
# SC-2.x — file type / size validation
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3')
def test_invalid_extension_rejected_with_400(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(
        client, name='spreadsheet.xlsx', content=b'not really xlsx',
        content_type='application/vnd.ms-excel',
    )

    assert response.status_code == 400
    assert 'error' in response.json()
    assert Invoice.objects.count() == 0
    s3_mock.assert_not_called()
    extract_mock.assert_not_called()


@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3')
def test_txt_extension_rejected_with_400(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(client, name='notes.txt', content=b'plain text', content_type='text/plain')

    assert response.status_code == 400
    assert Invoice.objects.count() == 0


@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3')
def test_oversize_file_rejected_with_400(s3_mock, extract_mock, settings):
    settings.MAX_UPLOAD_MB = 1  # 1 MB limit for this test
    client = _authed_client()
    oversized_content = b'x' * (2 * 1024 * 1024)  # 2 MB > 1 MB limit
    response = _post_file(client, name='big.pdf', content=oversized_content)

    assert response.status_code == 400
    assert Invoice.objects.count() == 0


@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice', return_value=FULL_EXTRACTION)
@patch(f'{PIPELINE}.upload_to_s3', return_value='invoices/abc123.pdf')
def test_valid_pdf_accepted_enters_pipeline(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(client)

    assert response.status_code == 201
    assert Invoice.objects.count() == 1


@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice', return_value=FULL_EXTRACTION)
@patch(f'{PIPELINE}.upload_to_s3', return_value='invoices/def456.png')
def test_valid_png_accepted_enters_pipeline(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(client, name='receipt.png', content=b'\x89PNG fake bytes', content_type='image/png')

    assert response.status_code == 201
    assert Invoice.objects.count() == 1


# ---------------------------------------------------------------------------
# SC-3.x — duplicate detection (dedup BEFORE S3 / OpenAI)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3')
def test_duplicate_file_rejected_with_409_and_exact_message(s3_mock, extract_mock):
    content = b'%PDF-1.4 duplicate content'

    Invoice.objects.create(
        filename='already-uploaded.pdf',
        file_hash=compute_sha256(content),
        s3_key='invoices/existing.pdf',
    )

    client = _authed_client()
    response = _post_file(client, name='same-file-different-name.pdf', content=content)

    assert response.status_code == 409
    assert response.json()['error'] == DUPLICATE_MESSAGE
    assert Invoice.objects.count() == 1  # no new row created

    # S3 and OpenAI must NOT be called on duplicate — dedup short-circuits first
    s3_mock.assert_not_called()
    extract_mock.assert_not_called()


# ---------------------------------------------------------------------------
# SC-4.x / §5.2 — S3 failure and OpenAI degraded path
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3', side_effect=S3UploadError('boom'))
def test_s3_failure_returns_502_no_row_no_openai_call(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(client)

    assert response.status_code == 502
    assert 'error' in response.json()
    assert Invoice.objects.count() == 0
    s3_mock.assert_called_once()
    extract_mock.assert_not_called()


@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice', return_value=NULL_EXTRACTION)
@patch(f'{PIPELINE}.upload_to_s3', return_value='invoices/degraded123.pdf')
def test_openai_failure_returns_201_degraded_with_exact_message_and_null_fields(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(client, name='unreadable.pdf')

    assert response.status_code == 201
    body = response.json()
    assert body['message'] == DEGRADED_MESSAGE

    invoice_data = body['invoice']
    assert invoice_data['invoice_date'] is None
    assert invoice_data['total_amount'] is None
    assert invoice_data['tax_amount'] is None
    assert invoice_data['currency'] is None

    # Row IS persisted (S3 object kept, NEVER ROLLBACK policy)
    assert Invoice.objects.count() == 1
    invoice = Invoice.objects.get()
    assert invoice.s3_key == 'invoices/degraded123.pdf'
    assert invoice.invoice_date is None
    assert invoice.total_amount is None
    assert invoice.tax_amount is None
    assert invoice.currency is None

    s3_mock.assert_called_once()
    extract_mock.assert_called_once()


# ---------------------------------------------------------------------------
# SC-5.x — successful full pipeline persistence
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice', return_value=FULL_EXTRACTION)
@patch(f'{PIPELINE}.upload_to_s3', return_value='invoices/success789.pdf')
def test_successful_pipeline_persists_invoice_with_extracted_data(s3_mock, extract_mock):
    client = _authed_client()
    response = _post_file(client, name='good-invoice.pdf')

    assert response.status_code == 201
    body = response.json()
    assert body['message'] != DEGRADED_MESSAGE

    invoice_data = body['invoice']
    assert invoice_data['invoice_date'] == '2024-03-15'
    assert invoice_data['total_amount'] == 1250.00
    assert invoice_data['tax_amount'] == 200.00
    assert invoice_data['currency'] == 'USD'

    assert Invoice.objects.count() == 1
    invoice = Invoice.objects.get()
    assert invoice.s3_key == 'invoices/success789.pdf'
    assert str(invoice.invoice_date) == '2024-03-15'
    assert invoice.total_amount == pytest.approx(1250.00)
    assert invoice.tax_amount == pytest.approx(200.00)
    assert invoice.currency == 'USD'
    assert invoice.filename == 'good-invoice.pdf'


# ---------------------------------------------------------------------------
# Auth guard
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice')
@patch(f'{PIPELINE}.upload_to_s3')
def test_unauthenticated_upload_returns_401(s3_mock, extract_mock):
    client = Client()  # not authenticated
    response = _post_file(client)

    assert response.status_code == 401
    assert Invoice.objects.count() == 0
    s3_mock.assert_not_called()
    extract_mock.assert_not_called()
