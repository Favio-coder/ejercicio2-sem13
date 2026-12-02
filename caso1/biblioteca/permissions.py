"""Permisos personalizados (RF4)."""
from rest_framework import permissions

from .models import LIMITE_PRESTAMOS_ACTIVOS, Usuario


class EsAdministrador(permissions.BasePermission):
    """Bibliotecario jefe / superusuario."""

    message = "Solo el administrador puede realizar esta acción."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.es_admin)


class EsBibliotecarioOAdmin(permissions.BasePermission):
    """Personal de atención (bibliotecario) o administrador."""

    message = "Solo bibliotecarios o administradores pueden realizar esta acción."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.es_personal)


class EsDocenteOInvestigador(permissions.BasePermission):
    """Usuarios con permisos extendidos: reservar libros / solicitar adquisiciones."""

    message = "Solo docentes o investigadores pueden reservar libros o solicitar adquisiciones."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.tiene_permisos_extendidos)


class IsOwnerOrReadOnly(permissions.BasePermission):
    """
    Lectura para cualquier usuario autenticado; escritura solo para el dueño
    del recurso o el administrador.
    """

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        propietario = obj if isinstance(obj, Usuario) else getattr(obj, "usuario", None)
        return propietario == request.user or request.user.es_admin


class EsPropietarioOAdmin(permissions.BasePermission):
    """El préstamo solo lo consulta su propietario o el personal de biblioteca."""

    message = "Solo puede consultar sus propios préstamos."

    def has_object_permission(self, request, view, obj):
        return obj.usuario_id == request.user.id or request.user.es_personal


class PuedeCrearPrestamo(permissions.BasePermission):
    """
    Permiso personalizado: verifica que el usuario destino del préstamo no
    supere el límite de 5 préstamos sin devolver y que tenga carnet activo.
    """

    message = f"El usuario ya tiene {LIMITE_PRESTAMOS_ACTIVOS} préstamos activos (límite alcanzado)."

    def has_permission(self, request, view):
        if request.method != "POST":
            return True
        usuario_id = request.data.get("usuario_id") or request.data.get("usuario")
        if not usuario_id:
            return True  # la validación del serializer informará el campo faltante
        try:
            usuario = Usuario.objects.get(pk=usuario_id)
        except (Usuario.DoesNotExist, ValueError, TypeError):
            return True
        if not usuario.carnet_activo:
            self.message = "El usuario no tiene el carnet de biblioteca activo."
            return False
        return usuario.prestamos_sin_devolver().count() < LIMITE_PRESTAMOS_ACTIVOS
