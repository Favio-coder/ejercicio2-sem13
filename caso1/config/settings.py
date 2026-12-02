"""
Configuración del proyecto - CASO 1: API REST Biblioteca Central UNCP.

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
    "django-insecure-biblioteca-uncp-solo-para-desarrollo-cambiar-en-produccion",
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
    "django_filters",
    "drf_spectacular",
    "corsheaders",
    # Proyecto
    "biblioteca",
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
    "biblioteca.middleware.AuditoriaMiddleware",      # Logs de auditoría de la API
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

# Usuario personalizado: estudiante, docente, investigador, bibliotecario, admin
AUTH_USER_MODEL = "biblioteca.Usuario"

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
    # RF4: Token (para apps/sistemas externos) + Session (para el admin web / browsable API)
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "biblioteca.authentication.ExpiringTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    # RF5: paginación por número de página, 20 ítems por página
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    # RF5: filtrado exacto, búsqueda full-text y ordenamiento dinámico
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "biblioteca.filters.OrderingConAliasFilter",
    ],
    # RF4: throttling global (anónimos / autenticados). Burst se aplica al catálogo.
    "DEFAULT_THROTTLE_CLASSES": [
        "biblioteca.throttles.AnonRateThrottleConLog",
        "biblioteca.throttles.UserRateThrottleConLog",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.environ.get("THROTTLE_ANON", "100/hour"),
        "user": os.environ.get("THROTTLE_USER", "1000/hour"),
        "burst": os.environ.get("THROTTLE_BURST", "20/minute"),
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}

# Expiración de tokens (requisito no funcional de seguridad)
TOKEN_TTL_HORAS = int(os.environ.get("TOKEN_TTL_HORAS", "24"))

# --- Documentación OpenAPI 3.0 ---------------------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "API Biblioteca Central UNCP",
    "DESCRIPTION": (
        "API RESTful para la gestión de libros, préstamos y usuarios de la "
        "Biblioteca Central de la Universidad Nacional del Centro del Perú.\n\n"
        "**Autenticación:** envíe el encabezado `Authorization: Token <token>` "
        "obtenido en `POST /api/auth/token/`."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "EstadoPrestamoEnum": "biblioteca.models.Prestamo.Estado",
        "EstadoReservaEnum": "biblioteca.models.Reserva.Estado",
    },
    "TAGS": [
        {"name": "Libros", "description": "Catálogo bibliográfico (RF1)"},
        {"name": "Préstamos", "description": "Préstamos, devoluciones y vencidos (RF2)"},
        {"name": "Usuarios", "description": "Usuarios y perfiles (RF3)"},
        {"name": "Autenticación", "description": "Obtención y revocación de tokens (RF4)"},
        {"name": "Autores", "description": "Autores del catálogo"},
        {"name": "Reservas", "description": "Reservas y solicitudes de adquisición (docentes)"},
    ],
}

# --- CORS (RF6) ---------------------------------------------------------------
CORS_ALLOWED_ORIGINS = [
    "https://campus.uncp.edu.pe",
    "https://app-movil.uncp.edu.pe",
    # Orígenes de desarrollo local (cliente de prueba)
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/api/.*$"

# --- CSRF / HTTPS (RF6 + requisitos no funcionales) ---------------------------
# La API usa tokens: DRF solo exige CSRF cuando la petición se autentica por
# sesión (admin web / browsable API), por eso las peticiones con token quedan
# exentas de CSRF mientras el admin web lo mantiene.
CSRF_TRUSTED_ORIGINS = ["https://campus.uncp.edu.pe", "https://app-movil.uncp.edu.pe"]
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
        "biblioteca.auditoria": {"handlers": ["auditoria"], "level": "INFO", "propagate": False},
        "biblioteca.throttling": {"handlers": ["throttling", "console"], "level": "WARNING", "propagate": False},
    },
}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
