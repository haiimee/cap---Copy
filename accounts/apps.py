import logging

from django.apps import AppConfig

logger = logging.getLogger('rise.auth')


def _client_ip(request):
    """Best-effort client IP for audit log entries."""
    if request is None:
        return '-'
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '-')


class AccountsConfig(AppConfig):
    name = 'accounts'

    def ready(self):
        from django.contrib.auth.signals import (
            user_logged_in,
            user_login_failed,
            user_logged_out,
        )
        from django.dispatch import receiver

        @receiver(user_logged_in)
        def log_login_success(sender, request, user, **kwargs):
            logger.info(
                'login.success user=%s role=%s ip=%s',
                user.get_username(),
                getattr(user, 'role', '-'),
                _client_ip(request),
            )

        @receiver(user_login_failed)
        def log_login_failed(sender, credentials, request=None, **kwargs):
            logger.warning(
                'login.failed username=%s ip=%s',
                (credentials or {}).get('username', '-'),
                _client_ip(request),
            )

        @receiver(user_logged_out)
        def log_logout(sender, request, user, **kwargs):
            logger.info(
                'login.logout user=%s ip=%s',
                user.get_username() if user else '-',
                _client_ip(request),
            )
