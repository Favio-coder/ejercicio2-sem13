"""Clases de paginación (RF5)."""
from rest_framework.pagination import LimitOffsetPagination, PageNumberPagination


class CatalogoPagination(PageNumberPagination):
    """20 ítems por página (PAGE_SIZE); el cliente puede pedir hasta 60 con ?page_size=."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 60


class PrestamoLimitOffsetPagination(LimitOffsetPagination):
    """LimitOffset para endpoints específicos (préstamos, vencidos, usuarios): ?limit=10&offset=20."""

    default_limit = 20
    max_limit = 100
