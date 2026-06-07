"""Shared pytest fixtures / environment shims for the backend test suite.

Compatibility shim: Django's `AdminEmailHandler.emit()` crashes under
Python 3.14 (Context.__copy__ incompatibility — `'super' object has no
attribute 'dicts'`) whenever a 5xx response triggers `log_response()` ->
`logger.error(...)`. pytest-django forces `settings.DEBUG = False` during
the test run (see `django.test.utils.setup_test_environment`), which makes
the `require_debug_false`-filtered `mail_admins` handler active for the
`django` logger — and any test asserting a 502/500 response then crashes in
Django's own logging/email-reporting code, not in application code.

This is purely a test-environment issue (no admin emails are ever sent in
tests; `EMAIL_BACKEND` is the locmem backend). We remove the `mail_admins`
handler from the `django` logger for the duration of the test session so
502/500 assertions can run without tripping this unrelated framework bug.
"""
import logging

import pytest


@pytest.fixture(autouse=True, scope='session')
def _disable_mail_admins_handler():
    django_logger = logging.getLogger('django')
    removed = [h for h in django_logger.handlers if h.__class__.__name__ == 'AdminEmailHandler']
    for handler in removed:
        django_logger.removeHandler(handler)

    yield

    for handler in removed:
        django_logger.addHandler(handler)
