"""Throttling con logs para análisis (RF5 + RF7)."""
import logging

from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle

logger = logging.getLogger("tienda.throttling")


class LogThrottleMixin:
    """Registra en logs/throttling.log cada petición bloqueada con HTTP 429."""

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
    """60 requests/hora para invitados (catálogo) - evita scraping de precios."""


class UserRateThrottleConLog(LogThrottleMixin, UserRateThrottle):
    """2000 requests/hora para usuarios autenticados."""


class CheckoutRateThrottle(LogThrottleMixin, UserRateThrottle):
    """10 checkouts/hora por usuario - previene abuso del checkout."""

    scope = "checkout"


class SearchRateThrottle(LogThrottleMixin, SimpleRateThrottle):
    """100 búsquedas/hora (solo cuenta peticiones con ?search=)."""

    scope = "search"

    def get_cache_key(self, request, view):
        if not request.query_params.get("search"):
            return None  # None = no se aplica throttling a esta petición
        ident = request.user.pk if request.user and request.user.is_authenticated else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
