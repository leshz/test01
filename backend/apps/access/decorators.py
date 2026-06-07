"""Auth guard for protected views.

Wraps function-based views; requires `request.session['authenticated']` to be
truthy (set by the login view on a successful static-access-key check).
"""
from functools import wraps

from django.http import JsonResponse


def require_auth(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.session.get('authenticated'):
            return JsonResponse({'error': 'Authentication required'}, status=401)
        return view_func(request, *args, **kwargs)

    return _wrapped
