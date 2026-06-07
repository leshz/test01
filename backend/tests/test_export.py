"""Export (CSV) and dashboard tests — REQ-7, REQ-8 (Phase 4, T-04.6)."""
import csv
import io
import json
from datetime import date
from decimal import Decimal

import pytest
from django.conf import settings
from django.test import Client

from apps.invoices.models import Invoice
from apps.invoices.services.listing import CSV_COLUMNS

EXPORT_URL = '/api/export'
DASHBOARD_URL = '/api/dashboard'


def _authed_client():
    client = Client()
    response = client.post(
        '/api/login',
        data=json.dumps({'access_key': settings.ACCESS_KEY}),
        content_type='application/json',
    )
    assert response.status_code == 200
    return client


def _seed_invoices():
    Invoice.objects.create(
        invoice_date=date(2024, 3, 15),
        total_amount=Decimal('1250.00'),
        tax_amount=Decimal('200.00'),
        currency='USD',
        filename='invoice-1.pdf',
        file_hash='hash-1',
        s3_key='invoices/hash-1.pdf',
    )
    Invoice.objects.create(
        invoice_date=None,
        total_amount=Decimal('100.00'),
        tax_amount=None,
        currency=None,
        filename='invoice-2.png',
        file_hash='hash-2',
        s3_key='invoices/hash-2.png',
    )


@pytest.mark.django_db
def test_export_returns_csv_with_headers_and_correct_row_count():
    _seed_invoices()
    client = _authed_client()
    response = client.get(EXPORT_URL)

    assert response.status_code == 200
    assert response['Content-Type'] == 'text/csv'
    assert 'attachment' in response['Content-Disposition']
    assert 'invoices.csv' in response['Content-Disposition']

    content = response.content.decode('utf-8')
    reader = csv.reader(io.StringIO(content))
    rows = list(reader)

    assert rows[0] == CSV_COLUMNS
    assert rows[0] == ['invoice_date', 'total_amount', 'tax_amount', 'currency', 'filename', 'created_at']
    assert len(rows) == 1 + 2  # header + 2 invoices


@pytest.mark.django_db
def test_export_null_values_are_empty_strings_not_sentinels():
    _seed_invoices()
    client = _authed_client()
    response = client.get(EXPORT_URL)

    content = response.content.decode('utf-8')
    reader = csv.DictReader(io.StringIO(content))
    rows = {row['filename']: row for row in reader}

    null_row = rows['invoice-2.png']
    assert null_row['invoice_date'] == ''
    assert null_row['tax_amount'] == ''
    assert null_row['currency'] == ''
    assert 'None' not in content
    assert 'null' not in content

    full_row = rows['invoice-1.pdf']
    assert full_row['invoice_date'] == '2024-03-15'
    assert full_row['total_amount'] == '1250.00'
    assert full_row['tax_amount'] == '200.00'
    assert full_row['currency'] == 'USD'


@pytest.mark.django_db
def test_export_unauthenticated_returns_401():
    client = Client()
    response = client.get(EXPORT_URL)

    assert response.status_code == 401


@pytest.mark.django_db
def test_dashboard_returns_correct_aggregates_excluding_nulls():
    # [100, 200, 300, null, 500] -> total_value 1100; [10, 20, null, null, 50] -> total_tax 80
    values = [
        (Decimal('100.00'), Decimal('10.00')),
        (Decimal('200.00'), Decimal('20.00')),
        (Decimal('300.00'), None),
        (None, None),
        (Decimal('500.00'), Decimal('50.00')),
    ]
    for i, (total, tax) in enumerate(values):
        Invoice.objects.create(
            invoice_date=None,
            total_amount=total,
            tax_amount=tax,
            currency='USD',
            filename=f'inv-{i}.pdf',
            file_hash=f'hash-{i}',
            s3_key=f'invoices/hash-{i}.pdf',
        )

    client = _authed_client()
    response = client.get(DASHBOARD_URL)

    assert response.status_code == 200
    body = response.json()
    assert body['total_invoices'] == 5
    assert Decimal(body['total_value']) == Decimal('1100.00')
    assert Decimal(body['total_tax']) == Decimal('80.00')


@pytest.mark.django_db
def test_dashboard_recent_uploads_shows_latest_ten_of_fifteen():
    for i in range(15):
        Invoice.objects.create(
            invoice_date=None,
            total_amount=Decimal('1.00'),
            tax_amount=None,
            currency='USD',
            filename=f'inv-{i:02d}.pdf',
            file_hash=f'hash-{i:02d}',
            s3_key=f'invoices/hash-{i:02d}.pdf',
        )

    client = _authed_client()
    response = client.get(DASHBOARD_URL)

    assert response.status_code == 200
    body = response.json()
    assert body['total_invoices'] == 15
    assert len(body['recent_invoices']) == 10

    # Ordered by created_at descending → most recently created first
    created_ats = [row['created_at'] for row in body['recent_invoices']]
    assert created_ats == sorted(created_ats, reverse=True)


@pytest.mark.django_db
def test_dashboard_unauthenticated_returns_401():
    client = Client()
    response = client.get(DASHBOARD_URL)

    assert response.status_code == 401
