from .base import *

DEBUG = False
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000

# Railway terminates TLS at its proxy/load balancer; Django sits behind it and
# sees the internal connection as plain HTTP unless told to trust the proxy's
# "X-Forwarded-Proto" header. Without this, request.is_secure() returns False,
# Django treats the request as insecure, and SESSION_COOKIE_SECURE-dependent
# behavior misbehaves (which is what made it LOOK like Secure=True was the
# problem — it wasn't; the proxy trust setting was missing).
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Frontend and backend run on different Railway subdomains (cross-site from the
# browser's perspective). 'Lax' cookies are NOT sent on fetch/XHR requests across
# sites, which breaks session persistence right after login. 'None' allows it —
# and browsers REQUIRE Secure=True whenever SameSite=None is used (browsers
# silently DISCARD the cookie if Secure=False is paired with SameSite=None —
# that combination is strictly worse than the original Lax problem).
SESSION_COOKIE_SAMESITE = 'None'
SESSION_COOKIE_SECURE = True
