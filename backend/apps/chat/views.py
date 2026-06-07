"""Deterministic chat command router (Phase 4, T-04.3).

CRITICAL: routing is pure Python string matching — NO LLM call is ever made
to decide which command to invoke (design §2.1, §2.2.1; REQ-6).
"""
import json

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from apps.access.decorators import require_auth
from apps.invoices.services.listing import list_invoices

#: Exact fallback string for unknown commands / free text — locked by design+spec.
OFF_TOPIC_MESSAGE = "This assistant only supports invoice management operations."

HELP_TEXT = (
    "Available commands:\n"
    "- Upload a file (PDF, PNG, JPG, JPEG) to process an invoice\n"
    "- /LIST — view processed invoices\n"
    "- /EXPORT — download a CSV of all invoices\n"
    "- /HELP — show this message"
)

TABLE_COLUMNS = ['Date', 'Total', 'Tax', 'Currency', 'Filename']


def _serialize_table_rows():
    rows = []
    for invoice in list_invoices():
        rows.append([
            invoice.invoice_date.isoformat() if invoice.invoice_date else '',
            str(invoice.total_amount) if invoice.total_amount is not None else '',
            str(invoice.tax_amount) if invoice.tax_amount is not None else '',
            invoice.currency or '',
            invoice.filename,
        ])
    return rows


@require_auth
@require_POST
def chat_view(request):
    """POST /api/chat — `{"message": "<string>"}`.

    Pure deterministic dispatch on `message.strip().upper()`. No LLM call.
    """
    try:
        payload = json.loads(request.body or b'{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Malformed JSON body.'}, status=400)

    message = payload.get('message')
    if not isinstance(message, str):
        return JsonResponse({'error': 'Field "message" (string) is required.'}, status=400)

    cmd = message.strip().upper()

    if cmd == '/LIST':
        return JsonResponse({
            'type': 'table',
            'columns': TABLE_COLUMNS,
            'rows': _serialize_table_rows(),
        })

    if cmd == '/EXPORT':
        return JsonResponse({
            'type': 'download',
            'url': '/api/export',
            'filename': 'invoices.csv',
        })

    if cmd == '/HELP':
        return JsonResponse({
            'type': 'help',
            'text': HELP_TEXT,
        })

    return JsonResponse({
        'type': 'text',
        'text': OFF_TOPIC_MESSAGE,
    })
