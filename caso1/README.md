# Caso 1 · API REST de la Biblioteca Central UNCP

API REST construida con **Django 5.2 + Django REST Framework 3.18** para gestionar el catálogo,
los préstamos y los usuarios de la Biblioteca Central de la UNCP. Incluye un **frontend SPA**
(HTML + CSS + JavaScript sin frameworks) que consume la API, con portadas reales obtenidas de
Open Library.

## Instalación y ejecución

```powershell
cd caso1
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python populate_data.py          # migra y carga datos de prueba (usa --reset para reiniciar)
python manage.py runserver
```

| Recurso | URL |
|---|---|
| Frontend (catálogo) | http://127.0.0.1:8000/ |
| API navegable | http://127.0.0.1:8000/api/ |
| Swagger UI | http://127.0.0.1:8000/api/docs/ |
| ReDoc | http://127.0.0.1:8000/api/redoc/ |
| Esquema OpenAPI 3.0 | http://127.0.0.1:8000/api/schema/ |
| Admin de Django | http://127.0.0.1:8000/admin/ |

Tests: `python manage.py test biblioteca` (21 tests).
Postman: importa `postman_collection.json` y cambia `base_url` si usas otro puerto.

### Cuentas de prueba

| Usuario | Rol | Contraseña |
|---|---|---|
| `admin` | Administrador (superusuario) | `Admin2026!` |
| `bibliotecario1`, `bibliotecario2` | Bibliotecario | `Biblio2026!` |
| `estudiante1` … `estudiante8` | Estudiante | `Biblio2026!` |
| `docente1`, `docente2` | Docente | `Biblio2026!` |
| `investigador1` | Investigador | `Biblio2026!` |

Datos generados por `populate_data`: 64 libros (portadas reales), 60 autores, 14 usuarios,
36 préstamos (activos, vencidos y devueltos), reservas y solicitudes de adquisición.

## Arquitectura

```
Cliente (SPA / Postman / app móvil)
        │  HTTP + JSON   (Authorization: Token …)
        ▼
CorsMiddleware ─► AuditoriaMiddleware (logs/auditoria.log)
        ▼
DefaultRouter (/api/…)
        ▼
ViewSets ──► Authentication (ExpiringToken / Session)
   │      ──► Permissions (roles, propietario, límite de préstamos)
   │      ──► Throttling (anon 100/h, user 1000/h, burst 20/min → logs/throttling.log)
   │      ──► Filtros (django-filter, search, ordering) + Paginación
   ▼
Serializers (nested, HATEOAS, validaciones)  ──►  Models (ORM)  ──►  SQLite
```

```
caso1/
├── config/                 settings (DRF, CORS, CSRF, logging, OpenAPI), urls
├── biblioteca/
│   ├── models.py           Usuario, Autor, Libro, Prestamo, Reserva, SolicitudAdquisicion
│   ├── serializers.py      serialización nested, HATEOAS y diferenciada por rol
│   ├── views.py            ViewSets + @action (estadisticas, reservar, devolver, vencidos, perfil)
│   ├── permissions.py      permisos personalizados
│   ├── throttles.py        throttling con logs
│   ├── filters.py          LibroFilter, PrestamoFilter, ordenamiento con alias
│   ├── pagination.py       PageNumber (20) y LimitOffset
│   ├── authentication.py   token con expiración (24 h)
│   ├── middleware.py       auditoría
│   ├── management/commands/populate_data.py
│   ├── templates/ + static/  frontend SPA
│   └── tests.py
├── herramientas/demo_throttling.py   script para provocar el HTTP 429
├── cliente_cors/index.html           cliente externo para probar CORS
└── postman_collection.json
```

## Endpoints principales

| Método | Endpoint | Descripción | Permiso |
|---|---|---|---|
| POST | `/api/auth/token/` | Login, devuelve token (expira en 24 h) | Público |
| POST | `/api/auth/logout/` | Revoca el token | Autenticado |
| GET | `/api/libros/` | Catálogo paginado (20) con filtros | Público |
| GET | `/api/libros/{id}/` | Detalle con autor anidado y `_links` HATEOAS | Público |
| POST/PUT/PATCH | `/api/libros/` | Crear / editar libros | Bibliotecario o admin |
| DELETE | `/api/libros/{id}/` | Eliminar | Solo admin (`IsAdminUser`) |
| GET | `/api/libros/estadisticas/` | Totales del catálogo | Público |
| POST | `/api/libros/{id}/reservar/` | Reservar un libro | Docente o investigador |
| GET | `/api/prestamos/` | Préstamos (propios; todos si es personal), LimitOffset | Autenticado |
| POST | `/api/prestamos/` | Registrar préstamo (valida stock y límite de 5) | Bibliotecario o admin |
| POST | `/api/prestamos/{id}/devolver/` | Devolución con cálculo de multa (S/ 2.00 por día) | Bibliotecario o admin |
| GET | `/api/prestamos/vencidos/` | Préstamos vencidos | Bibliotecario o admin |
| GET/PATCH | `/api/usuarios/perfil/` | Perfil propio (datos privados) | Autenticado |
| GET | `/api/usuarios/{id}/` | Datos públicos (privados si es uno mismo o admin) | Autenticado |
| GET/POST | `/api/reservas/`, `/api/adquisiciones/` | Reservas y solicitudes de compra | Autenticado |

### Ejemplos de filtros

```
/api/libros/?categoria=ingenieria&año__gte=2000&disponible=true&ordering=-año
/api/libros/?search=algoritmos
/api/libros/?page=2&page_size=40
/api/prestamos/?estado=vencido&limit=10&offset=0
```

### Ejemplo: registrar un préstamo

```http
POST /api/prestamos/
Authorization: Token <token_bibliotecario>
Content-Type: application/json

{ "usuario_id": 6, "libro_id": 20 }
```

Respuestas: `201` préstamo creado (el stock baja en 1), `400` sin stock o libro ya prestado al
usuario, `403` si el usuario ya tiene 5 préstamos activos o si quien llama no es bibliotecario.

## Decisiones de diseño

- **Serialización diferenciada**: `UsuarioPublicoSerializer` (otros usuarios), `UsuarioPrivadoSerializer`
  (uno mismo: email, teléfono, historial) y `UsuarioAdminSerializer`; el ViewSet elige según quién consulta.
- **HATEOAS**: `HyperlinkedIdentityField` y un bloque `_links` (self, autor, colección, misma categoría, reservar).
- **Concurrencia en préstamos**: `transaction.atomic` + `select_for_update` evitan prestar más ejemplares de los que hay.
- **Préstamos vencidos**: `PrestamoQuerySet.marcar_vencidos()` actualiza el estado antes de listar.
- **Throttling con logs**: cada 429 queda registrado en `logs/throttling.log` (scope, usuario, IP, ruta).
  El scope `burst` (20/min) se aplica al catálogo para frenar ráfagas.
- **Token con expiración**: `ExpiringTokenAuthentication` invalida tokens con más de 24 h y el login emite uno nuevo.
- **CORS**: solo `campus.uncp.edu.pe` y `app-movil.uncp.edu.pe` (más `localhost:5500` para pruebas),
  con `CORS_ALLOW_CREDENTIALS` y restringido a `/api/`. CSRF se mantiene para sesión y admin.
  Con `DEBUG=0` se activan HTTPS, HSTS y cookies seguras.
- **Filtro en español**: el parámetro `año` (y `año__gte`) se expone tal como pide la guía, aunque el
  campo del modelo se llama `anio`.

## Evidencias

Las capturas están en [`../capturas/caso1/`](../capturas/caso1/):

| Rango | Contenido |
|---|---|
| 01–15 | Estructura, entorno, settings, modelos, serializers, viewsets, router, permisos, throttles y filtros |
| 16–18 | Migraciones + populate_data, tests (21 OK) y esquema OpenAPI validado |
| 19–31 | Frontend: catálogo, filtros, búsqueda, detalle HATEOAS, paginación, login, préstamos, reservas y gestión |
| 32–40 | API navegable, Swagger, ReDoc, LimitOffset y admin |
| 41–48 | Pruebas HTTP: token, permisos 401/403, CRUD, filtros, préstamo y stock, límite de 5, devolución y reservas |
| 49–50 | Throttling (HTTP 429) |
| 51–54 | CORS: preflight, origen permitido, cabeceras y origen bloqueado |
| 55 | Logs de auditoría |
