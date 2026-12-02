# Caso 2 · API REST de TecnoMarket Perú (e-commerce)

API REST con **Django 5.2 + Django REST Framework 3.18** para el marketplace de tecnología
TecnoMarket: catálogo, carrito, órdenes con flujo de estados, reseñas verificadas y webhooks
para pasarelas de pago y couriers. Incluye una **tienda web SPA** (HTML + CSS + JavaScript) con
imágenes reales de productos.

## Instalación y ejecución

```powershell
cd caso2
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python populate_data.py          # migra y carga datos de prueba (usa --reset para reiniciar)
python manage.py runserver
```

| Recurso | URL |
|---|---|
| Tienda web | http://127.0.0.1:8000/ |
| API navegable | http://127.0.0.1:8000/api/ |
| Swagger UI | http://127.0.0.1:8000/api/docs/ |
| ReDoc | http://127.0.0.1:8000/api/redoc/ |
| Admin de Django | http://127.0.0.1:8000/admin/ |

Tests: `python manage.py test tienda` (20 tests).
Postman: importa `postman_collection.json`.

### Cuentas de prueba

| Usuario | Rol | Contraseña |
|---|---|---|
| `admin` | Administrador | `Admin2026!` |
| `tecnomarket`, `istore`, `gamerzone`, `accesoriosexpress` | Vendedor (tienda oficial) | `Tecno2026!` |
| `cliente1` … `cliente16` | Cliente | `Tecno2026!` |

Cupones: `CYBERWOW` (15 %), `BIENVENIDA10` (10 %), `BLACKFRIDAY` (inactivo, para probar el error).

Datos generados por `populate_data`: 6 categorías, 105 productos con 293 imágenes reales,
21 usuarios, 58 órdenes en todos los estados y 105 reseñas de compradores verificados.

## Arquitectura

```
Tienda web / app móvil / pasarelas de pago / couriers
        │  HTTP + JSON  (Token DRF · Bearer JWT · X-Webhook-Secret)
        ▼
CorsMiddleware ─► AuditoriaMiddleware
        ▼
DefaultRouter (/api/…)
        ▼
ViewSets ──► Permisos (rol, propietario, comprador verificado, firma de webhook)
   │      ──► Throttling (anon 60/h · user 2000/h · checkout 10/h · search 100/h)
   │      ──► django-filter + search + ordering · Paginación (24 / LimitOffset)
   ▼
Serializers ──► services.py (checkout atómico, cancelación) ──► Models ──► SQLite
```

```
caso2/
├── config/                settings (DRF, JWT, CORS, CSRF, logging, OpenAPI), urls
├── tienda/
│   ├── models.py          Usuario, Categoria, Producto, ImagenProducto, Cupon, Carrito,
│   │                      ItemCarrito, Orden, ItemOrden, Resena
│   ├── serializers.py     producto (nested, imágenes, rating), carrito, orden, reseña, webhooks
│   ├── services.py        crear_orden_desde_carrito / cancelar_orden (transacciones)
│   ├── views.py           ViewSets + @action, auth, registro y webhooks
│   ├── permissions.py     permisos personalizados
│   ├── throttles.py       checkout 10/h, búsqueda 100/h, con logs
│   ├── filters.py         ProductoFilter, OrdenFilter, ResenaFilter
│   ├── data/productos.json
│   ├── templates/ + static/  tienda SPA
│   └── tests.py
├── herramientas/demo_throttling.py
├── cliente_cors/index.html
└── postman_collection.json
```

## Endpoints principales

| Método | Endpoint | Descripción | Permiso |
|---|---|---|---|
| POST | `/api/auth/token/` · `/api/auth/registro/` · `/api/auth/logout/` | Token DRF, registro y logout | Público / autenticado |
| POST | `/api/auth/jwt/` · `/api/auth/jwt/refresh/` | JWT para apps móviles | Público |
| GET | `/api/productos/` | Catálogo (24 por página) con filtros | Público |
| GET | `/api/productos/{id}/` | Detalle: imágenes, especificaciones, rating y enlaces a reseñas | Público |
| GET | `/api/productos/{id}/reseñas/` · `/api/productos/marcas/` | `@action` | Público |
| POST/PATCH | `/api/productos/` | Crear o editar productos propios | Vendedor o admin |
| DELETE | `/api/productos/{id}/` | Eliminar | Admin |
| GET | `/api/carrito/` | Carrito actual con subtotal, cupón e IGV | Propietario |
| POST | `/api/carrito/agregar/` · `actualizar/` · `eliminar/` · `vaciar/` · `cupon/` | Gestión del carrito | Propietario |
| POST | `/api/carrito/checkout/` | Convierte el carrito en orden (10 por hora) | Propietario |
| GET | `/api/ordenes/` · `/api/ordenes/mis-ordenes/` | Órdenes (LimitOffset) | Propietario / admin / vendedor |
| PATCH | `/api/ordenes/{id}/` | Cambiar estado (genera seguimiento al pasar a *enviada*) | Admin o vendedor |
| POST | `/api/ordenes/{id}/cancelar/` | Cancelar (solo *pendiente*, devuelve stock) | Comprador o admin |
| GET | `/api/ordenes/resumen/` | Reporte de ventas | Admin |
| GET/POST | `/api/reseñas/` | Reseñas (crear solo si compró el producto) | Público / comprador |
| POST | `/api/webhooks/pagos/` · `/api/webhooks/logistica/` | Integraciones externas | Header `X-Webhook-Secret` |

Flujo de estados de una orden: `pendiente → pagada → enviada → entregada`
(`pendiente` y `pagada` también pueden pasar a `cancelada`).

### Ejemplos de filtros

```
/api/productos/?categoria=laptops&precio_min=2000&precio_max=8000&disponible=true&ordering=-precio
/api/productos/?marca=apple&con_descuento=true&ordering=precio
/api/productos/?search=gaming laptop
/api/ordenes/?estado=pagada&limit=10&offset=0
```

### Ejemplo: checkout

```http
POST /api/carrito/checkout/
Authorization: Token <token_cliente>
Content-Type: application/json

{ "direccion_envio": "Av. Javier Prado Este 4200, Surco, Lima", "metodo_pago": "culqi" }
```

Devuelve `201` con la orden: ítems con el precio del momento de la compra, subtotal, descuento,
IGV, total, entrega estimada entre 3 y 5 días y número de seguimiento.

## Decisiones de diseño

- **Snapshot de precios**: `ItemOrden` guarda SKU, nombre, imagen y precio al momento de la compra,
  así la orden no cambia si después se edita el producto.
- **Checkout atómico** (`services.py`): `transaction.atomic` + `select_for_update` validan y descuentan
  el stock sin carreras, desactivan el carrito y suman puntos de fidelidad.
- **Un carrito activo por usuario**: `UniqueConstraint` condicional.
- **IGV incluido**: los precios en Perú ya incluyen el IGV (18 %); el carrito lo desglosa.
- **Transiciones validadas**: `Orden.TRANSICIONES` + `OrdenEstadoSerializer` rechazan saltos inválidos.
- **Reseñas verificadas**: `EsCompradorVerificado` (403) y una sola reseña por producto (400).
- **Webhooks**: sin token de usuario; se autentican con un secreto compartido comparado con
  `hmac.compare_digest`, y no aplican throttling.
- **Throttling por scope**: el de búsqueda solo cuenta peticiones con `?search=`; el de checkout
  solo cuenta el checkout. Cada 429 se registra en `logs/throttling.log`.
- **CORS**: `tecnomarket.pe`, `app.tecnomarket.pe` y `admin.tecnomarket.pe` (más `localhost:5500`
  para pruebas), con credenciales y restringido a `/api/`.

## Evidencias

Las capturas están en [`../capturas/caso2/`](../capturas/caso2/):

| Rango | Contenido |
|---|---|
| 01–19 | Estructura, entorno, settings, modelos, serializers, viewsets, router, permisos, throttles, filtros y servicio de checkout |
| 20–22 | Migraciones + populate_data, tests (20 OK) y esquema OpenAPI validado |
| 23–40 | Tienda web: inicio, filtros, búsqueda, detalle, paginación, login, carrito, cupón, checkout, órdenes, cancelación y paneles de admin y vendedor |
| 41–50 | API navegable, Swagger, ReDoc, LimitOffset y admin |
| 51–62 | Pruebas HTTP: Token y JWT, registro, permisos, CRUD, filtros, carrito, checkout, estados, cancelación, reseñas y webhooks |
| 63–66 | Throttling: checkout 10/h, búsqueda 100/h, anónimo 60/h |
| 67–70 | CORS: preflight, origen permitido, cabeceras y origen bloqueado |
| 71 | Logs de auditoría |
