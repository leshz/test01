from .base import *

DEBUG = False
SESSION_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000

# Frontend and backend run on different Railway subdomains (cross-site from the
# browser's perspective). 'Lax' cookies are NOT sent on fetch/XHR requests across
# sites, which breaks session persistence right after login. 'None' allows it —
# and browsers REQUIRE Secure=True (set above) whenever SameSite=None is used.
SESSION_COOKIE_SAMESITE = 'None'
