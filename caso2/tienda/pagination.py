"""Paginación (RF6)."""
from rest_framework.pagination import LimitOffsetPagination, PageNumberPagination


class ProductoPagination(PageNumberPagination):
    """24 productos por página (grilla de 4x6 / 3x8)."""

    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 96


class OrdenLimitOffsetPagination(LimitOffsetPagination):
    """LimitOffset para órdenes: 50 ítems por defecto (?limit=50&offset=0)."""

    default_limit = 50
    max_limit = 200
