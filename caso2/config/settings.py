"""
Configuración del proyecto - CASO 2: API REST TecnoMarket Perú (e-commerce).

Django 5.2 + Django REST Framework. Agrupa en un solo lugar:
autenticación por token (con expiración), permisos, throttling,
paginación, filtrado, documentación OpenAPI (drf-spectacular), CORS,
CSRF y logs de auditoría / throttling.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Seguridad básica -------------------------------------------------------
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-tecnomarket-solo-para-desarrollo-cambiar-en-produccion",
)
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Terceros
    "rest_framework",
    "rest_framework.authtoken",
    "rest_framework_simplejwt",
    "django_filters",
    "drf_spectacular",
    "corsheaders",
    # Proyecto
    "tienda",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",          # Debe ir lo más arriba posible
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",      # CSRF se mantiene para el admin web
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "tienda.middleware.AuditoriaMiddleware",      # Logs de auditoría de la API
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# Usuario personalizado: administrador, vendedor (marketplace) y cliente
AUTH_USER_MODEL = "tienda.Usuario"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Django REST Framework ---------------------------------------------------
REST_FRAMEWORK = {
    # RF5: Token (DRF) + JWT (apps móviles) + Session (admin web / browsable API)
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "tienda.authentication.ExpiringTokenAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    # RF6: paginación por número de página, 24 ítems por página (catálogo)
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 24,
    # RF6: filtrado exacto/rangos, búsqueda full-text y ordenamiento dinámico
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    # RF5: throttling (anónimos, autenticados, checkout y búsquedas)
    "DEFAULT_THROTTLE_CLASSES": [
        "tienda.throttles.AnonRateThrottleConLog",
        "tienda.throttles.UserRateThrottleConLog",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.environ.get("THROTTLE_ANON", "60/hour"),
        "user": os.environ.get("THROTTLE_USER", "2000/hour"),
        "checkout": os.environ.get("THROTTLE_CHECKOUT", "10/hour"),
        "search": os.environ.get("THROTTLE_SEARCH", "100/hour"),
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}

# Expiración de tokens (requisito no funcional de seguridad)
TOKEN_TTL_HORAS = int(os.environ.get("TOKEN_TTL_HORAS", "24"))

# JWT opcional para la app móvil (django-rest-framework-simplejwt)
from datetime import timedelta  # noqa: E402

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# Secreto compartido para webhooks de pasarelas de pago y logística
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "whsec_tecnomarket_dev")
IGV = 0.18  # Impuesto General a las Ventas (Perú)

# --- Documentación OpenAPI 3.0 ---------------------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "API TecnoMarket Perú",
    "DESCRIPTION": (
        "API RESTful del e-commerce de productos tecnológicos TecnoMarket Perú: "
        "catálogo, carrito, órdenes, reseñas, marketplace y webhooks.\n\n"
        "**Autenticación:** `Authorization: Token <token>` (`POST /api/auth/token/`) "
        "o `Authorization: Bearer <jwt>` (`POST /api/auth/jwt/`)."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "EstadoOrdenEnum": "tienda.models.Orden.Estado",
        "MetodoPagoEnum": "tienda.models.Orden.MetodoPago",
        "RolUsuarioEnum": "tienda.models.Usuario.Rol",
    },
    "TAGS": [
        {"name": "Productos", "description": "Catálogo de productos (RF1)"},
        {"name": "Categorías", "description": "Categorías del catálogo"},
        {"name": "Carrito", "description": "Carrito de compras (RF2)"},
        {"name": "Órdenes", "description": "Órdenes de compra y flujo de estados (RF3)"},
        {"name": "Reseñas", "description": "Reseñas y calificaciones (RF4)"},
        {"name": "Autenticación", "description": "Token, JWT y registro (RF5)"},
        {"name": "Usuarios", "description": "Perfil, vendedores y administración"},
        {"name": "Webhooks", "description": "Integraciones de pasarelas de pago y logística"},
    ],
}

# --- CORS (RF7) ---------------------------------------------------------------
CORS_ALLOWED_ORIGINS = [
    "https://tecnomarket.pe",
    "https://app.tecnomarket.pe",
    "https://admin.tecnomarket.pe",
    # Orígenes de desarrollo local (cliente de prueba)
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/api/.*$"

# --- CSRF / HTTPS (RF7 + requisitos no funcionales) ---------------------------
# La API usa tokens: DRF solo exige CSRF cuando la petición se autentica por
# sesión (admin web / browsable API), por eso las peticiones con token quedan
# exentas de CSRF mientras el admin web lo mantiene.
CSRF_TRUSTED_ORIGINS = ["https://tecnomarket.pe", "https://admin.tecnomarket.pe"]
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --- Logging: auditoría y throttling -----------------------------------------
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{asctime}] {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
        "auditoria": {
            "class": "logging.FileHandler",
            "filename": LOG_DIR / "auditoria.log",
            "formatter": "simple",
            "encoding": "utf-8",
        },
        "throttling": {
            "class": "logging.FileHandler",
            "filename": LOG_DIR / "throttling.log",
            "formatter": "simple",
            "encoding": "utf-8",
        },
    },
    "loggers": {
        "tienda.auditoria": {"handlers": ["auditoria"], "level": "INFO", "propagate": False},
        "tienda.throttling": {"handlers": ["throttling", "console"], "level": "WARNING", "propagate": False},
    },
}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
