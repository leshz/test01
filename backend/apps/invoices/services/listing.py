"""Listing, dashboard-stats, and CSV export services (Phase 4, T-04.1/T-04.2).

Pure read-side services over the `invoices` table — no LLM, no external calls.
"""
import csv
from decimal import Decimal

from django.db.models import Count, QuerySet, Sum
from django.http import HttpResponse

from apps.invoices.models import Invoice

#: Default number of "recent uploads" shown on the dashboard (REQ-7, spec assumption #2).
RECENT_UPLOADS_LIMIT = 10

#: CSV column order — locked by design/spec (REQ-8).
CSV_COLUMNS = ['invoice_date', 'total_amount', 'tax_amount', 'currency', 'filename', 'created_at']


def list_invoices() -> QuerySet[Invoice]:
    """All invoices, most recent first (Invoice.Meta.ordering already does this)."""
    return Invoice.objects.all()


def dashboard_stats() -> dict:
    """Aggregate counts/sums for the dashboard (REQ-7, SC-7.1).

    Postgres SUM naturally excludes NULLs; an empty table yields SUM = None,
    which we normalize to Decimal('0.00').
    """
    aggregates = Invoice.objects.aggregate(
        total_invoices=Count('id'),
        total_value=Sum('total_amount'),
        total_tax=Sum('tax_amount'),
    )
    return {
        'total_invoices': aggregates['total_invoices'] or 0,
        'total_value': aggregates['total_value'] if aggregates['total_value'] is not None else Decimal('0.00'),
        'total_tax': aggregates['total_tax'] if aggregates['total_tax'] is not None else Decimal('0.00'),
    }


def export_csv() -> HttpResponse:
    """Build the `invoices.csv` attachment response (REQ-8, T-04.2).

    Uses the stdlib `csv` module. Null fields are written as empty strings,
    never the literal "None"/"null".
    """
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="invoices.csv"'

    writer = csv.writer(response)
    writer.writerow(CSV_COLUMNS)

    for invoice in list_invoices():
        writer.writerow([
            invoice.invoice_date.isoformat() if invoice.invoice_date else '',
            str(invoice.total_amount) if invoice.total_amount is not None else '',
            str(invoice.tax_amount) if invoice.tax_amount is not None else '',
            invoice.currency or '',
            invoice.filename,
            invoice.created_at.isoformat() if invoice.created_at else '',
        ])

    return response
