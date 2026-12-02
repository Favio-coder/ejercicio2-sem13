"""Routing automático con DefaultRouter (RF1-RF4)."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register(r"libros", views.LibroViewSet, basename="libro")
router.register(r"autores", views.AutorViewSet, basename="autor")
router.register(r"prestamos", views.PrestamoViewSet, basename="prestamo")
router.register(r"usuarios", views.UsuarioViewSet, basename="usuario")
router.register(r"reservas", views.ReservaViewSet, basename="reserva")
router.register(r"adquisiciones", views.SolicitudAdquisicionViewSet, basename="adquisicion")

urlpatterns = [
    path("auth/token/", views.obtener_token, name="auth-token"),
    path("auth/logout/", views.cerrar_sesion, name="auth-logout"),
    path("", include(router.urls)),
]
