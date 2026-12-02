"""Throttling con registro en logs (RF4 + RF6: logs de throttling para monitoreo)."""
import logging

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle

logger = logging.getLogger("biblioteca.throttling")


class LogThrottleMixin:
    """Registra en logs/throttling.log cada petición bloqueada (HTTP 429)."""

    def allow_request(self, request, view):
        permitido = super().allow_request(request, view)
        if not permitido:
            usuario = getattr(request.user, "username", None) or "anónimo"
            logger.warning(
                "THROTTLED scope=%s usuario=%s ip=%s %s %s",
                self.scope, usuario, self.get_ident(request), request.method, request.get_full_path(),
            )
        return permitido


class AnonRateThrottleConLog(LogThrottleMixin, AnonRateThrottle):
    """100 requests/hora para el catálogo público (anónimos)."""


class UserRateThrottleConLog(LogThrottleMixin, UserRateThrottle):
    """1000 requests/hora para usuarios autenticados."""


class BurstRateThrottle(LogThrottleMixin, UserRateThrottle):
    """20 requests/minuto: previene scraping del catálogo (aplica a anónimos y autenticados)."""

    scope = "burst"
