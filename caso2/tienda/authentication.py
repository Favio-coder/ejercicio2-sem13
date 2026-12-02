"""Autenticación por token con expiración (requisito: tokens con expiración)."""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.authentication import TokenAuthentication


class ExpiringTokenAuthentication(TokenAuthentication):
    """TokenAuthentication de DRF que invalida tokens con más de TOKEN_TTL_HORAS."""

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        limite = token.created + timedelta(hours=settings.TOKEN_TTL_HORAS)
        if timezone.now() > limite:
            token.delete()
            raise exceptions.AuthenticationFailed("El token ha expirado. Solicite uno nuevo.")
        return user, token
