"""Views for the invoices app — upload, export, and dashboard endpoints."""
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from apps.access.decorators import require_auth
from apps.invoices.models import Invoice
from apps.invoices.services.listing import (
    RECENT_UPLOADS_LIMIT,
    dashboard_stats,
    export_csv,
    list_invoices,
)
from apps.invoices.services.pipeline import (
    DuplicateError,
    PipelineResult,
    StorageError,
    ValidationError,
    process_upload,
)


def _serialize_invoice(invoice: Invoice) -> dict:
    return {
        'id': invoice.id,
        'invoice_date': invoice.invoice_date.isoformat() if invoice.invoice_date else None,
        'total_amount': float(invoice.total_amount) if invoice.total_amount is not None else None,
        'tax_amount': float(invoice.tax_amount) if invoice.tax_amount is not None else None,
        'currency': invoice.currency,
        'filename': invoice.filename,
        'created_at': invoice.created_at.isoformat(),
    }


@require_auth
@require_POST
def upload_view(request):
    """POST /api/upload — multipart `file` field. Delegates to the pipeline service."""
    uploaded_file = request.FILES.get('file')
    if uploaded_file is None:
        return JsonResponse({'error': 'No file provided. Use the "file" field.'}, status=400)

    try:
        result: PipelineResult = process_upload(uploaded_file)
    except ValidationError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except DuplicateError as exc:
        return JsonResponse({'error': exc.message}, status=409)
    except StorageError as exc:
        return JsonResponse({'error': "We couldn't store your file. Please try again."}, status=502)

    body = {'invoice': _serialize_invoice(result.invoice)}
    if result.degraded:
        body['message'] = result.message
    else:
        body['message'] = "Your invoice was processed successfully."

    return JsonResponse(body, status=201)


@require_auth
@require_GET
def export_view(request):
    """GET /api/export — streams `invoices.csv` as an attachment (REQ-8)."""
    return export_csv()


@require_auth
@require_GET
def dashboard_view(request):
    """GET /api/dashboard — aggregate stats + recent uploads (REQ-7)."""
    stats = dashboard_stats()
    recent = list_invoices()[:RECENT_UPLOADS_LIMIT]

    return JsonResponse({
        'total_invoices': stats['total_invoices'],
        'total_value': str(stats['total_value']),
        'total_tax': str(stats['total_tax']),
        'recent_invoices': [_serialize_invoice(invoice) for invoice in recent],
    })
