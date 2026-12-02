"""Middleware de auditoría: registra operaciones sobre la API (requisito de seguridad)."""
import logging
import time

logger = logging.getLogger("biblioteca.auditoria")

EXCLUIDOS = ("/api/docs", "/api/redoc", "/api/schema")


class AuditoriaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        inicio = time.perf_counter()
        response = self.get_response(request)
        if request.path.startswith("/api/") and not request.path.startswith(EXCLUIDOS):
            usuario = getattr(getattr(request, "user", None), "username", "") or "anónimo"
            logger.info(
                "%s %s status=%s usuario=%s ip=%s %.1fms",
                request.method, request.get_full_path(), response.status_code, usuario,
                request.META.get("REMOTE_ADDR"), (time.perf_counter() - inicio) * 1000,
            )
        return response
