"""End-to-end smoke test — full happy-path user journey (Phase 7, T-07.3).

This is the documented E2E smoke script for the Tax Tracker Agent MVP. It
walks a single Django test client through the COMPLETE user journey exactly
as a real user would experience it through the frontend:

    login -> upload -> list (chat /LIST) -> export (CSV) -> dashboard -> logout

External services (S3 and OpenAI/gpt-4o) are mocked at the same boundary the
upload pipeline calls through (`apps.invoices.services.pipeline.upload_to_s3`
/ `.extract_invoice`) so this script:

  * runs in CI and locally without real AWS/OpenAI credentials,
  * incurs zero API cost,
  * is fully deterministic (no network flakiness).

It serves a dual purpose:
  1. REGRESSION GUARD — if any endpoint in the chain breaks (auth, pipeline,
     chat router, export, dashboard, session teardown), this single test
     fails and pinpoints the integration seam that broke.
  2. LIVING DOCUMENTATION — it is, by construction, an executable description
     of the integration contract between the seven public endpoints
     (login, upload, chat, export, dashboard, logout, session) and is the
     best starting point for anyone trying to understand how the pieces fit
     together end-to-end.
"""
import csv
import io
import json
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from apps.invoices.models import Invoice
from apps.invoices.services.extraction import InvoiceExtraction

PIPELINE = 'apps.invoices.services.pipeline'

KNOWN_EXTRACTION = InvoiceExtraction(
    invoice_date='2024-05-01',
    total_amount=999.99,
    tax_amount=159.99,
    currency='USD',
)
KNOWN_S3_KEY = 'invoices/e2e-smoke-known.pdf'
KNOWN_FILENAME = 'e2e-smoke-invoice.pdf'


@pytest.mark.django_db
@patch(f'{PIPELINE}.extract_invoice', return_value=KNOWN_EXTRACTION)
@patch(f'{PIPELINE}.upload_to_s3', return_value=KNOWN_S3_KEY)
def test_full_user_journey_login_upload_list_export_dashboard_logout(s3_mock, extract_mock):
    client = Client()

    # -----------------------------------------------------------------
    # Step 0 — pre-login: session reports unauthenticated
    # -----------------------------------------------------------------
    session_response = client.get('/api/session')
    assert session_response.status_code == 200
    assert session_response.json()['authenticated'] is False

    # -----------------------------------------------------------------
    # Step 1 — POST /api/login with the real ACCESS_KEY -> 200, session set
    # -----------------------------------------------------------------
    login_response = client.post(
        '/api/login',
        data=json.dumps({'access_key': settings.ACCESS_KEY}),
        content_type='application/json',
    )
    assert login_response.status_code == 200
    assert login_response.json()['authenticated'] is True

    session_after_login = client.get('/api/session')
    assert session_after_login.status_code == 200
    assert session_after_login.json()['authenticated'] is True

    # -----------------------------------------------------------------
    # Step 2 — POST /api/upload with a valid mock PDF -> 201, Invoice created
    #          (S3 + OpenAI mocked to return a successful, known extraction)
    # -----------------------------------------------------------------
    upload = SimpleUploadedFile(
        KNOWN_FILENAME,
        b'%PDF-1.4 e2e smoke test invoice bytes',
        content_type='application/pdf',
    )
    upload_response = client.post('/api/upload', data={'file': upload})

    assert upload_response.status_code == 201
    upload_body = upload_response.json()
    assert upload_body['message'] == "Your invoice was processed successfully."

    invoice_data = upload_body['invoice']
    assert invoice_data['invoice_date'] == '2024-05-01'
    assert invoice_data['total_amount'] == 999.99
    assert invoice_data['tax_amount'] == 159.99
    assert invoice_data['currency'] == 'USD'
    assert invoice_data['filename'] == KNOWN_FILENAME

    assert Invoice.objects.count() == 1
    invoice = Invoice.objects.get()
    assert invoice.s3_key == KNOWN_S3_KEY

    s3_mock.assert_called_once()
    extract_mock.assert_called_once()

    # -----------------------------------------------------------------
    # Step 3 — POST /api/chat {"message": "/LIST"} -> 200, table contains
    #          the uploaded invoice's data
    # -----------------------------------------------------------------
    list_response = client.post(
        '/api/chat',
        data=json.dumps({'message': '/LIST'}),
        content_type='application/json',
    )
    assert list_response.status_code == 200
    list_body = list_response.json()
    assert list_body['type'] == 'table'

    rows = list_body['rows']
    assert len(rows) == 1
    row = rows[0]
    # TABLE_COLUMNS = ['Date', 'Total', 'Tax', 'Currency', 'Filename']
    assert row[0] == '2024-05-01'
    assert row[1] == '999.99'
    assert row[2] == '159.99'
    assert row[3] == 'USD'
    assert row[4] == KNOWN_FILENAME

    # -----------------------------------------------------------------
    # Step 4 — GET /api/export -> 200, CSV contains the invoice row
    # -----------------------------------------------------------------
    export_response = client.get('/api/export')
    assert export_response.status_code == 200
    assert export_response['Content-Type'] == 'text/csv'
    assert 'invoices.csv' in export_response['Content-Disposition']

    csv_content = b''.join(export_response.streaming_content).decode('utf-8') \
        if export_response.streaming else export_response.content.decode('utf-8')
    reader = csv.reader(io.StringIO(csv_content))
    csv_rows = list(reader)

    assert csv_rows[0] == ['invoice_date', 'total_amount', 'tax_amount', 'currency', 'filename', 'created_at']
    assert len(csv_rows) == 2  # header + 1 invoice row
    data_row = csv_rows[1]
    assert data_row[0] == '2024-05-01'
    assert data_row[1] == '999.99'
    assert data_row[2] == '159.99'
    assert data_row[3] == 'USD'
    assert data_row[4] == KNOWN_FILENAME

    # -----------------------------------------------------------------
    # Step 5 — GET /api/dashboard -> 200, stats reflect the one upload
    # -----------------------------------------------------------------
    dashboard_response = client.get('/api/dashboard')
    assert dashboard_response.status_code == 200
    dashboard_body = dashboard_response.json()

    assert dashboard_body['total_invoices'] == 1
    assert dashboard_body['total_value'] == '999.99'
    assert dashboard_body['total_tax'] == '159.99'
    assert len(dashboard_body['recent_invoices']) == 1
    assert dashboard_body['recent_invoices'][0]['filename'] == KNOWN_FILENAME

    # -----------------------------------------------------------------
    # Step 6 — POST /api/logout -> 200
    # -----------------------------------------------------------------
    logout_response = client.post('/api/logout')
    assert logout_response.status_code == 200
    assert logout_response.json()['authenticated'] is False

    # -----------------------------------------------------------------
    # Step 7 — GET /api/session -> confirms session was cleared
    # -----------------------------------------------------------------
    final_session_response = client.get('/api/session')
    assert final_session_response.status_code == 200
    assert final_session_response.json()['authenticated'] is False
