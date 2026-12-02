"""Permisos personalizados (RF5)."""
import hmac

from django.conf import settings
from rest_framework import permissions

from .models import ItemOrden, Orden


class EsAdministrador(permissions.BasePermission):
    message = "Solo el administrador de la plataforma puede realizar esta acción."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.es_admin)


class PuedeVender(permissions.BasePermission):
    """Custom permission: vendedores del marketplace (o admin) pueden publicar productos."""

    message = "Solo vendedores registrados en el marketplace pueden publicar productos."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and (u.es_vendedor or u.es_admin))


class EsPropietarioProductoOAdmin(permissions.BasePermission):
    """Solo el vendedor dueño del producto o el administrador lo pueden modificar."""

    message = "Solo puede modificar sus propios productos."

    def has_object_permission(self, request, view, obj):
        return obj.vendedor_id == request.user.id or request.user.es_admin


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Lectura libre; escritura solo para el propietario (campo `usuario`) o el admin."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.usuario_id == request.user.id or request.user.es_admin


class EsPropietarioOAdmin(permissions.BasePermission):
    message = "Solo puede consultar sus propias órdenes."

    def has_object_permission(self, request, view, obj):
        u = request.user
        if obj.usuario_id == u.id or u.es_admin:
            return True
        # Un vendedor puede ver las órdenes que contienen sus productos
        return u.es_vendedor and obj.items.filter(vendedor=u).exists()


class PuedeActualizarOrden(permissions.BasePermission):
    """Actualizar estado: administrador o vendedor de algún producto de la orden."""

    message = "Solo el administrador o el vendedor del producto pueden actualizar el estado."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and (u.es_admin or u.es_vendedor))

    def has_object_permission(self, request, view, obj):
        return request.user.es_admin or obj.items.filter(vendedor=request.user).exists()


class EsCompradorVerificado(permissions.BasePermission):
    """Custom permission: solo quien compró el producto puede reseñarlo."""

    message = "Solo puede reseñar productos que ha comprado."

    def has_permission(self, request, view):
        if request.method != "POST":
            return True
        producto_id = request.data.get("producto")
        if not producto_id or not request.user.is_authenticated:
            return True  # el serializer/IsAuthenticated informan el error adecuado
        return ItemOrden.objects.filter(
            orden__usuario=request.user, producto_id=producto_id
        ).exclude(orden__estado=Orden.Estado.CANCELADA).exists()


class FirmaWebhookValida(permissions.BasePermission):
    """Sistemas externos (pasarelas / logística) se autentican con un secreto compartido."""

    message = "Firma de webhook inválida."

    def has_permission(self, request, view):
        firma = request.headers.get("X-Webhook-Secret", "")
        return hmac.compare_digest(firma, settings.WEBHOOK_SECRET)
