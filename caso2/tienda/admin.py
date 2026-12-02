from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Carrito, Categoria, Cupon, ImagenProducto, ItemOrden, Orden, Producto, Resena, Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ["username", "get_full_name", "rol", "nombre_tienda", "puntos"]
    list_filter = ["rol"]
    fieldsets = UserAdmin.fieldsets + (
        ("TecnoMarket", {"fields": ("rol", "telefono", "direccion", "distrito", "nombre_tienda", "puntos")}),
    )


class ImagenInline(admin.TabularInline):
    model = ImagenProducto
    extra = 0


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ["sku", "nombre", "marca", "categoria", "precio", "descuento", "stock", "vendedor"]
    list_filter = ["categoria", "marca"]
    search_fields = ["sku", "nombre", "marca"]
    inlines = [ImagenInline]
    list_select_related = ["categoria", "vendedor"]


class ItemOrdenInline(admin.TabularInline):
    model = ItemOrden
    extra = 0


@admin.register(Orden)
class OrdenAdmin(admin.ModelAdmin):
    list_display = ["id", "usuario", "estado", "metodo_pago", "total", "numero_seguimiento", "fecha_creacion"]
    list_filter = ["estado", "metodo_pago"]
    inlines = [ItemOrdenInline]


admin.site.register(Categoria)
admin.site.register(Cupon)
admin.site.register(Carrito)
admin.site.register(Resena)
