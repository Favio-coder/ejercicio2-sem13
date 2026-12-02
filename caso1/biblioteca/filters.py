"""Filtros personalizados (RF1 / RF5)."""
import django_filters
from rest_framework.filters import OrderingFilter

from .models import Libro, Prestamo


class LibroFilter(django_filters.FilterSet):
    """
    Filtros exactos y por rango del catálogo:
      ?categoria=ingenieria   ?año__gte=2020   ?disponible=true   ?autor=3
    Se aceptan también las variantes ASCII (anio__gte, anio__lte).
    """

    categoria = django_filters.ChoiceFilter(choices=Libro.Categoria.choices)
    año = django_filters.NumberFilter(field_name="anio", label="Año exacto")
    año__gte = django_filters.NumberFilter(field_name="anio", lookup_expr="gte", label="Año desde")
    año__lte = django_filters.NumberFilter(field_name="anio", lookup_expr="lte", label="Año hasta")
    anio__gte = django_filters.NumberFilter(field_name="anio", lookup_expr="gte", label="Año desde (ASCII)")
    anio__lte = django_filters.NumberFilter(field_name="anio", lookup_expr="lte", label="Año hasta (ASCII)")
    disponible = django_filters.BooleanFilter(method="filtrar_disponible", label="Disponible")
    editorial = django_filters.CharFilter(lookup_expr="icontains")

    class Meta:
        model = Libro
        fields = ["categoria", "autor", "piso"]

    def filtrar_disponible(self, queryset, name, value):
        return queryset.filter(stock__gt=0) if value else queryset.filter(stock=0)


class PrestamoFilter(django_filters.FilterSet):
    fecha_desde = django_filters.DateFilter(field_name="fecha_prestamo", lookup_expr="gte")
    fecha_hasta = django_filters.DateFilter(field_name="fecha_prestamo", lookup_expr="lte")

    class Meta:
        model = Prestamo
        fields = ["estado", "usuario", "libro"]


class OrderingConAliasFilter(OrderingFilter):
    """
    OrderingFilter que acepta los nombres en español con tilde/ñ del enunciado:
      ?ordering=-año   ?ordering=título
    y los traduce a los campos reales del modelo (anio, titulo).
    """

    ALIAS = {"año": "anio", "título": "titulo"}

    def get_ordering(self, request, queryset, view):
        params = request.query_params.get(self.ordering_param)
        if params:
            campos = []
            for campo in (p.strip() for p in params.split(",")):
                signo = "-" if campo.startswith("-") else ""
                nombre = campo.lstrip("-")
                campos.append(signo + self.ALIAS.get(nombre, nombre))
            ordering = self.remove_invalid_fields(queryset, campos, view, request)
            if ordering:
                return ordering
        return self.get_default_ordering(view)
