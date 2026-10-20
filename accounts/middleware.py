"""Lightweight per-IP rate limiting for anonymous, unauthenticated endpoints.

DRF's throttles never run for anonymous users on permission-protected API
views (``permission_denied`` raises ``NotAuthenticated`` before
``check_throttles``), so the login form — the main anonymous attack surface —
needs its own guard. This middleware counts login POSTs per IP using Django's
cache and returns 429 once the window budget is spent.
"""

import time

from django.core.cache import cache
from django.http import HttpResponse

WINDOW_SECONDS = 300
MAX_ATTEMPTS = 10
CACHE_KEY = 'ratelimit:login:{ip}'


class LoginRateLimitMiddleware:
    """Throttle POSTs to the login endpoint per client IP address."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._is_login_post(request) and not self._allow(self._client_ip(request)):
            return HttpResponse(
                'Too many sign-in attempts. Please wait a few minutes and try again.',
                status=429,
                content_type='text/plain',
            )
        return self.get_response(request)

    @staticmethod
    def _is_login_post(request):
        return request.method == 'POST' and request.path.rstrip('/') == '/login'

    @staticmethod
    def _client_ip(request):
        forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
        if forwarded:
            return forwarded.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', 'unknown')

    @staticmethod
    def _allow(ident):
        key = CACHE_KEY.format(ip=ident)
        now = time.time()
        history = [stamp for stamp in cache.get(key, []) if stamp > now - WINDOW_SECONDS]
        if len(history) >= MAX_ATTEMPTS:
            cache.set(key, history, WINDOW_SECONDS)
            return False
        history.append(now)
        cache.set(key, history, WINDOW_SECONDS)
        return True
