from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Autor, Libro, Prestamo, Reserva, SolicitudAdquisicion, Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ["username", "get_full_name", "tipo", "carrera", "carnet_activo"]
    list_filter = ["tipo", "carnet_activo"]
    fieldsets = UserAdmin.fieldsets + (
        ("Biblioteca", {"fields": ("tipo", "codigo", "carrera", "telefono", "carnet_activo")}),
    )


@admin.register(Autor)
class AutorAdmin(admin.ModelAdmin):
    list_display = ["nombre", "nacionalidad"]
    search_fields = ["nombre"]


@admin.register(Libro)
class LibroAdmin(admin.ModelAdmin):
    list_display = ["titulo", "autor", "anio", "categoria", "stock", "piso", "estante"]
    list_filter = ["categoria", "piso"]
    search_fields = ["titulo", "isbn", "autor__nombre"]
    list_select_related = ["autor"]


@admin.register(Prestamo)
class PrestamoAdmin(admin.ModelAdmin):
    list_display = ["libro", "usuario", "fecha_prestamo", "fecha_devolucion", "estado"]
    list_filter = ["estado"]
    list_select_related = ["libro", "usuario"]


admin.site.register(Reserva)
admin.site.register(SolicitudAdquisicion)
