"""Chat command router tests — REQ-6 (Phase 4, T-04.6).

The router is deterministic (pure string matching, no LLM). These tests
assert the dispatch table directly through the HTTP layer.
"""
import json
from datetime import date
from decimal import Decimal

import pytest
from django.conf import settings
from django.test import Client

from apps.chat.views import HELP_TEXT, OFF_TOPIC_MESSAGE, TABLE_COLUMNS
from apps.invoices.models import Invoice

CHAT_URL = '/api/chat'


def _authed_client():
    client = Client()
    response = client.post(
        '/api/login',
        data=json.dumps({'access_key': settings.ACCESS_KEY}),
        content_type='application/json',
    )
    assert response.status_code == 200
    return client


def _post_message(client, message):
    return client.post(CHAT_URL, data=json.dumps({'message': message}), content_type='application/json')


@pytest.mark.django_db
def test_list_returns_table_with_seeded_invoices():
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
        total_amount=None,
        tax_amount=None,
        currency=None,
        filename='invoice-2.png',
        file_hash='hash-2',
        s3_key='invoices/hash-2.png',
    )

    client = _authed_client()
    response = _post_message(client, '/LIST')

    assert response.status_code == 200
    body = response.json()
    assert body['type'] == 'table'
    assert body['columns'] == TABLE_COLUMNS
    assert len(body['rows']) == 2

    # Most recent first (Invoice.Meta.ordering = -created_at) → invoice-2 then invoice-1
    assert body['rows'][0] == ['', '', '', '', 'invoice-2.png']
    assert body['rows'][1] == ['2024-03-15', '1250.00', '200.00', 'USD', 'invoice-1.pdf']


@pytest.mark.django_db
def test_help_returns_command_list():
    client = _authed_client()
    response = _post_message(client, '/HELP')

    assert response.status_code == 200
    body = response.json()
    assert body['type'] == 'help'
    assert body['text'] == HELP_TEXT
    assert '/LIST' in body['text']
    assert '/EXPORT' in body['text']
    assert '/HELP' in body['text']


@pytest.mark.django_db
def test_export_command_returns_download_descriptor():
    client = _authed_client()
    response = _post_message(client, '/EXPORT')

    assert response.status_code == 200
    body = response.json()
    assert body == {'type': 'download', 'url': '/api/export', 'filename': 'invoices.csv'}


@pytest.mark.django_db
def test_free_text_returns_exact_fallback_message():
    client = _authed_client()
    response = _post_message(client, "What is my total tax liability?")

    assert response.status_code == 200
    body = response.json()
    assert body == {'type': 'text', 'text': OFF_TOPIC_MESSAGE}
    assert body['text'] == "This assistant only supports invoice management operations."


@pytest.mark.django_db
def test_files_command_is_not_special_cased_returns_fallback():
    client = _authed_client()
    response = _post_message(client, '/FILES')

    assert response.status_code == 200
    body = response.json()
    assert body == {'type': 'text', 'text': OFF_TOPIC_MESSAGE}


@pytest.mark.django_db
def test_lowercase_list_is_routed_case_insensitively():
    Invoice.objects.create(
        invoice_date=date(2024, 1, 1),
        total_amount=Decimal('10.00'),
        tax_amount=Decimal('1.00'),
        currency='COP',
        filename='lower.pdf',
        file_hash='hash-lower',
        s3_key='invoices/hash-lower.pdf',
    )

    client = _authed_client()
    response = _post_message(client, '/list')

    assert response.status_code == 200
    body = response.json()
    assert body['type'] == 'table'
    assert len(body['rows']) == 1


@pytest.mark.django_db
def test_unauthenticated_chat_returns_401():
    client = Client()
    response = _post_message(client, '/HELP')

    assert response.status_code == 401
