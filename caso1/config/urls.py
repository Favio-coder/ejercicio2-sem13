"""URLs raíz: frontend, admin web, API y documentación OpenAPI."""
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from biblioteca.views import inicio

urlpatterns = [
    path("", inicio, name="inicio"),
    path("admin/", admin.site.urls),
    path("api/", include("biblioteca.urls")),
    path("api-auth/", include("rest_framework.urls")),  # login del browsable API (sesión + CSRF)
    # Documentación (RF5)
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

admin.site.site_header = "Biblioteca Central UNCP"
admin.site.site_title = "Biblioteca UNCP"
admin.site.index_title = "Administración de la biblioteca"
