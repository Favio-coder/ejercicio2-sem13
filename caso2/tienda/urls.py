"""Routing automático (DefaultRouter) + autenticación + webhooks."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import views

router = DefaultRouter()
router.register(r"productos", views.ProductoViewSet, basename="producto")
router.register(r"categorias", views.CategoriaViewSet, basename="categoria")
router.register(r"carrito", views.CarritoViewSet, basename="carrito")
router.register(r"ordenes", views.OrdenViewSet, basename="orden")
router.register(r"reseñas", views.ResenaViewSet, basename="resena")
router.register(r"usuarios", views.UsuarioViewSet, basename="usuario")

urlpatterns = [
    # Autenticación: Token DRF, JWT (apps móviles), registro y logout
    path("auth/token/", views.obtener_token, name="auth-token"),
    path("auth/registro/", views.registro, name="auth-registro"),
    path("auth/logout/", views.cerrar_sesion, name="auth-logout"),
    path("auth/jwt/", TokenObtainPairView.as_view(), name="jwt-obtener"),
    path("auth/jwt/refresh/", TokenRefreshView.as_view(), name="jwt-refresh"),
    # Webhooks de sistemas externos
    path("webhooks/pagos/", views.webhook_pagos, name="webhook-pagos"),
    path("webhooks/logistica/", views.webhook_logistica, name="webhook-logistica"),
    path("", include(router.urls)),
]
