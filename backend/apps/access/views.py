"""Authentication views for the access app.

Auth model (per design — static shared-string gate, NOT JWT/dynamic tokens):
- ACCESS_KEY is a single static string read from the environment (settings.ACCESS_KEY).
- Login compares the submitted candidate against ACCESS_KEY using
  hmac.compare_digest (constant-time, timing-attack safe).
- On match: request.session['authenticated'] = True (signed-cookie session,
  carries only a boolean flag — no per-login token is generated).
- On mismatch: 401, no session is created.
"""
import hmac
import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET


@require_POST
def login_view(request):
    """POST /api/login — body: {"access_key": "<candidate>"}"""
    try:
        body = json.loads(request.body or b'{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Malformed JSON body'}, status=400)

    candidate = body.get('access_key')
    if not isinstance(candidate, str):
        return JsonResponse({'error': 'Malformed JSON body'}, status=400)

    if hmac.compare_digest(candidate, settings.ACCESS_KEY):
        request.session['authenticated'] = True
        return JsonResponse({'authenticated': True}, status=200)

    return JsonResponse(
        {'authenticated': False, 'error': 'Invalid access key'}, status=401
    )


@require_POST
def logout_view(request):
    """POST /api/logout — flushes the session."""
    request.session.flush()
    return JsonResponse({'authenticated': False}, status=200)


@require_GET
def session_view(request):
    """GET /api/session — bootstrap check, no auth required to call."""
    return JsonResponse(
        {'authenticated': bool(request.session.get('authenticated', False))},
        status=200,
    )
