"""Auth tests — REQ-1 (SC-1.1 .. SC-1.5).

Auth model under test: a single static shared ACCESS_KEY string compared via
hmac.compare_digest. No JWT, no per-login token generation. Session is a
Django signed-cookie session carrying only a boolean `authenticated` flag.

Sessions use SESSION_ENGINE = signed_cookies — no DB table involved, so
@pytest.mark.django_db is not required for these tests.
"""
import json

from django.conf import settings
from django.http import JsonResponse
from django.test import Client, RequestFactory

from apps.access.decorators import require_auth

VALID_KEY = settings.ACCESS_KEY
WRONG_KEY = VALID_KEY + '-wrong'


def _login(client, key=VALID_KEY):
    return client.post(
        '/api/login',
        data=json.dumps({'access_key': key}),
        content_type='application/json',
    )


# ---------------------------------------------------------------------------
# SC-1.1 — valid access_key -> 200, authenticated: true, session cookie set
# ---------------------------------------------------------------------------
def test_login_with_valid_key_returns_200_and_sets_session():
    client = Client()
    response = _login(client)

    assert response.status_code == 200
    assert response.json() == {'authenticated': True}
    assert client.session.get('authenticated') is True
    assert settings.SESSION_COOKIE_NAME in response.cookies


# ---------------------------------------------------------------------------
# SC-1.2 — wrong access_key -> 401, authenticated: false, no session created
# ---------------------------------------------------------------------------
def test_login_with_wrong_key_returns_401_and_no_session():
    client = Client()
    response = _login(client, key=WRONG_KEY)

    assert response.status_code == 401
    body = response.json()
    assert body['authenticated'] is False
    assert 'error' in body
    assert client.session.get('authenticated') is None


def test_login_with_malformed_json_returns_400():
    client = Client()
    response = client.post(
        '/api/login', data='not-json', content_type='application/json'
    )
    assert response.status_code == 400


def test_login_with_missing_access_key_field_returns_400():
    client = Client()
    response = client.post(
        '/api/login', data=json.dumps({}), content_type='application/json'
    )
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# SC-1.3 / SC-1.4 — protected endpoints reject unauthenticated GET/POST
# ---------------------------------------------------------------------------
@require_auth
def _dummy_protected_view(request):
    return JsonResponse({'ok': True}, status=200)


def test_require_auth_rejects_unauthenticated_get_via_request_factory():
    factory = RequestFactory()
    request = factory.get('/protected')
    # RequestFactory requests have no session by default; emulate an empty one.
    request.session = {}

    response = _dummy_protected_view(request)

    assert response.status_code == 401
    assert json.loads(response.content) == {'error': 'Authentication required'}


def test_require_auth_rejects_unauthenticated_post_via_request_factory():
    factory = RequestFactory()
    request = factory.post('/protected')
    request.session = {}

    response = _dummy_protected_view(request)

    assert response.status_code == 401
    assert json.loads(response.content) == {'error': 'Authentication required'}


def test_require_auth_allows_authenticated_request():
    factory = RequestFactory()
    request = factory.get('/protected')
    request.session = {'authenticated': True}

    response = _dummy_protected_view(request)

    assert response.status_code == 200
    assert json.loads(response.content) == {'ok': True}


# ---------------------------------------------------------------------------
# SC-1.5 — session persists across requests
# ---------------------------------------------------------------------------
def test_session_persists_across_requests():
    client = Client()
    login_response = _login(client)
    assert login_response.status_code == 200

    session_response = client.get('/api/session')

    assert session_response.status_code == 200
    assert session_response.json() == {'authenticated': True}


def test_session_check_returns_false_when_not_authenticated():
    client = Client()
    response = client.get('/api/session')

    assert response.status_code == 200
    assert response.json() == {'authenticated': False}


# ---------------------------------------------------------------------------
# Logout flushes session
# ---------------------------------------------------------------------------
def test_logout_flushes_session():
    client = Client()
    assert _login(client).status_code == 200

    logout_response = client.post('/api/logout')
    assert logout_response.status_code == 200
    assert logout_response.json() == {'authenticated': False}

    session_response = client.get('/api/session')
    assert session_response.json() == {'authenticated': False}
