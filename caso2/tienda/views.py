"""
ViewSets de TecnoMarket (RF1-RF7).

Querysets optimizados con select_related / prefetch_related / annotate,
permisos por acción, @action personalizadas y throttling específico.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate
from django.db.models import Avg, Count, Prefetch, Q, Sum
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    action,
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.response import Response

from . import services
from .filters import OrdenFilter, ProductoFilter, ResenaFilter
from .models import Carrito, Categoria, Cupon, ItemCarrito, Orden, Producto, Resena, Usuario
from .pagination import OrdenLimitOffsetPagination, ProductoPagination
from .permissions import (
    EsAdministrador,
    EsCompradorVerificado,
    EsPropietarioOAdmin,
    EsPropietarioProductoOAdmin,
    FirmaWebhookValida,
    IsOwnerOrReadOnly,
    PuedeActualizarOrden,
    PuedeVender,
)
from .serializers import (
    ActualizarItemSerializer,
    AgregarItemSerializer,
    CarritoSerializer,
    CategoriaSerializer,
    CheckoutSerializer,
    CuponSerializer,
    ItemProductoSerializer,
    LoginSerializer,
    OrdenEstadoSerializer,
    OrdenSerializer,
    ProductoDetalleSerializer,
    ProductoSerializer,
    RegistroSerializer,
    ResenaSerializer,
    UsuarioPerfilSerializer,
    UsuarioPublicoSerializer,
    WebhookLogisticaSerializer,
    WebhookPagoSerializer,
)
from .throttles import (
    AnonRateThrottleConLog,
    CheckoutRateThrottle,
    SearchRateThrottle,
    UserRateThrottleConLog,
)

BASE_THROTTLES = [AnonRateThrottleConLog, UserRateThrottleConLog]

EJEMPLO_PRODUCTO = {
    "sku": "TM-LAP-DELL-XPS13-16",
    "nombre": "Dell XPS 13 9300 16GB/512GB",
    "descripcion": "Ultrabook con pantalla InfinityEdge de 13.4\" y procesador Intel Core i7.",
    "marca": "Dell",
    "categoria_id": 1,
    "precio": "5599.90",
    "descuento": 10,
    "stock": 12,
    "imagenes_urls": ["https://cdn.dummyjson.com/product-images/laptops/new-dell-xps-13-9300-laptop/1.webp"],
    "especificaciones": {"procesador": "Intel Core i7-1065G7", "ram": "16 GB", "almacenamiento": "512 GB SSD"},
}


def inicio(request):
    """Frontend (SPA) de la tienda que consume la API."""
    return render(request, "tienda/index.html")


# --------------------------------------------------------------------------- #
# RF1 - Catálogo de productos
# --------------------------------------------------------------------------- #
@extend_schema_view(
    list=extend_schema(
        tags=["Productos"], summary="Listar catálogo (24 por página)",
        description="Filtros: `categoria`, `marca`, `precio_min`, `precio_max`, `disponible`. "
        "Búsqueda: `search` (nombre, marca, descripción). Orden: `-precio`, `rating_promedio`, `-fecha_creacion`.",
        parameters=[
            OpenApiParameter("search", str, examples=[OpenApiExample("Gaming", value="gaming laptop")]),
            OpenApiParameter("ordering", str, examples=[OpenApiExample("Más caros", value="-precio")]),
        ],
    ),
    retrieve=extend_schema(tags=["Productos"], summary="Detalle con especificaciones completas"),
    create=extend_schema(tags=["Productos"], summary="Publicar producto (admin/vendedor)",
                         examples=[OpenApiExample("Nuevo producto", value=EJEMPLO_PRODUCTO, request_only=True)]),
    update=extend_schema(tags=["Productos"], summary="Actualizar (propio o admin)"),
    partial_update=extend_schema(tags=["Productos"], summary="Actualizar parcialmente (propio o admin)",
                                 examples=[OpenApiExample("Oferta", value={"descuento": 15, "stock": 30}, request_only=True)]),
    destroy=extend_schema(tags=["Productos"], summary="Eliminar (solo admin)"),
)
class ProductoViewSet(viewsets.ModelViewSet):
    filterset_class = ProductoFilter
    search_fields = ["nombre", "marca", "descripcion", "categoria__nombre", "sku"]
    ordering_fields = ["precio", "rating_promedio", "fecha_creacion", "nombre", "descuento", "stock"]
    ordering = ["-fecha_creacion"]
    pagination_class = ProductoPagination
    throttle_classes = BASE_THROTTLES + [SearchRateThrottle]

    def get_queryset(self):
        qs = (
            Producto.objects.select_related("categoria", "vendedor")
            .prefetch_related("imagenes")
            .annotate(rating_promedio=Avg("resenas__calificacion"), total_resenas=Count("resenas", distinct=True))
        )
        if self.action == "retrieve":
            qs = qs.prefetch_related("resenas")
        user = self.request.user
        if not (user.is_authenticated and (user.es_admin or user.es_vendedor)):
            qs = qs.filter(activo=True)
        return qs

    def get_serializer_class(self):
        return ProductoDetalleSerializer if self.action == "retrieve" else ProductoSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve", "resenas", "marcas"):
            return [permissions.AllowAny()]
        if self.action == "create":
            return [PuedeVender()]
        if self.action == "destroy":
            return [EsAdministrador()]
        return [permissions.IsAuthenticated(), EsPropietarioProductoOAdmin()]

    def perform_create(self, serializer):
        serializer.save(vendedor=self.request.user)

    @extend_schema(tags=["Reseñas"], summary="Reseñas de un producto", responses=ResenaSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="reseñas", url_name="resenas")
    def resenas(self, request, pk=None):
        producto = get_object_or_404(Producto, pk=pk)
        qs = producto.resenas.select_related("usuario", "producto")
        page = self.paginate_queryset(qs)
        data = ResenaSerializer(page, many=True, context={"request": request}).data
        return self.get_paginated_response(data)

    @extend_schema(tags=["Productos"], summary="Marcas disponibles (para filtros)",
                   responses=OpenApiResponse(description='[{"marca": "Apple", "total": 30}]'))
    @action(detail=False, methods=["get"], pagination_class=None)
    def marcas(self, request):
        datos = Producto.objects.filter(activo=True).values("marca").annotate(total=Count("id")).order_by("marca")
        return Response(list(datos))


@extend_schema_view(
    list=extend_schema(tags=["Categorías"]), retrieve=extend_schema(tags=["Categorías"]),
    create=extend_schema(tags=["Categorías"]), update=extend_schema(tags=["Categorías"]),
    partial_update=extend_schema(tags=["Categorías"]), destroy=extend_schema(tags=["Categorías"]),
)
class CategoriaViewSet(viewsets.ModelViewSet):
    queryset = Categoria.objects.annotate(total_productos=Count("productos", filter=Q(productos__activo=True)))
    serializer_class = CategoriaSerializer
    lookup_field = "slug"
    pagination_class = None
    throttle_classes = BASE_THROTTLES

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.AllowAny()]
        return [EsAdministrador()]


# --------------------------------------------------------------------------- #
# RF2 - Carrito de compras
# --------------------------------------------------------------------------- #
@extend_schema(tags=["Carrito"])
class CarritoViewSet(viewsets.GenericViewSet):
    """Carrito del usuario autenticado (solo el propietario puede verlo/modificarlo)."""

    queryset = Carrito.objects.none()  # el carrito se resuelve por usuario (ver get_carrito)
    serializer_class = CarritoSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_carrito(self):
        carrito = services.carrito_activo(self.request.user)
        return Carrito.objects.prefetch_related(
            Prefetch("items", queryset=ItemCarrito.objects.select_related("producto").prefetch_related("producto__imagenes"))
        ).select_related("cupon").get(pk=carrito.pk)

    def respuesta(self, code=status.HTTP_200_OK):
        return Response(CarritoSerializer(self.get_carrito(), context={"request": self.request}).data, status=code)

    @extend_schema(summary="Ver carrito actual", responses=CarritoSerializer)
    def list(self, request):
        return self.respuesta()

    @extend_schema(summary="Agregar producto", request=AgregarItemSerializer, responses=CarritoSerializer,
                   examples=[OpenApiExample("Agregar 2 unidades", value={"producto_id": 1, "cantidad": 2}, request_only=True)])
    @action(detail=False, methods=["post"])
    def agregar(self, request):
        carrito = services.carrito_activo(request.user)
        s = AgregarItemSerializer(data=request.data, context={"carrito": carrito})
        s.is_valid(raise_exception=True)
        item, creado = ItemCarrito.objects.get_or_create(
            carrito=carrito, producto=s.validated_data["producto"], defaults={"cantidad": s.validated_data["cantidad"]}
        )
        if not creado:
            item.cantidad += s.validated_data["cantidad"]
            item.save(update_fields=["cantidad"])
        carrito.save(update_fields=["actualizado"])
        return self.respuesta(status.HTTP_201_CREATED if creado else status.HTTP_200_OK)

    @extend_schema(summary="Eliminar producto del carrito", request=ItemProductoSerializer, responses=CarritoSerializer)
    @action(detail=False, methods=["post"])
    def eliminar(self, request):
        s = ItemProductoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        borrados, _ = ItemCarrito.objects.filter(
            carrito=services.carrito_activo(request.user), producto=s.validated_data["producto"]
        ).delete()
        if not borrados:
            return Response({"detail": "El producto no está en el carrito."}, status=status.HTTP_404_NOT_FOUND)
        return self.respuesta()

    @extend_schema(summary="Actualizar cantidad", request=ActualizarItemSerializer, responses=CarritoSerializer)
    @action(detail=False, methods=["post"])
    def actualizar(self, request):
        s = ActualizarItemSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        actualizados = ItemCarrito.objects.filter(
            carrito=services.carrito_activo(request.user), producto=s.validated_data["producto"]
        ).update(cantidad=s.validated_data["cantidad"])
        if not actualizados:
            return Response({"detail": "El producto no está en el carrito."}, status=status.HTTP_404_NOT_FOUND)
        return self.respuesta()

    @extend_schema(summary="Vaciar carrito completo", request=None, responses=CarritoSerializer)
    @action(detail=False, methods=["post"])
    def vaciar(self, request):
        carrito = services.carrito_activo(request.user)
        carrito.items.all().delete()
        carrito.cupon = None
        carrito.save(update_fields=["cupon"])
        return self.respuesta()

    @extend_schema(summary="Aplicar cupón de descuento", request=CuponSerializer, responses=CarritoSerializer,
                   examples=[OpenApiExample("Cupón", value={"codigo": "CYBERWOW"}, request_only=True)])
    @action(detail=False, methods=["post"])
    def cupon(self, request):
        s = CuponSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        cupon = Cupon.objects.filter(codigo__iexact=s.validated_data["codigo"], activo=True).first()
        if not cupon:
            return Response({"codigo": ["Cupón inválido o expirado."]}, status=status.HTTP_400_BAD_REQUEST)
        carrito = services.carrito_activo(request.user)
        carrito.cupon = cupon
        carrito.save(update_fields=["cupon"])
        return self.respuesta()

    @extend_schema(
        summary="Checkout: convertir carrito en orden", request=CheckoutSerializer,
        responses={201: OrdenSerializer, 429: OpenApiResponse(description="Más de 10 checkouts por hora")},
        examples=[OpenApiExample("Checkout", request_only=True, value={
            "direccion_envio": "Av. Javier Prado Este 4200, Surco, Lima", "metodo_pago": "culqi"})],
    )
    @action(detail=False, methods=["post"], throttle_classes=BASE_THROTTLES + [CheckoutRateThrottle])
    def checkout(self, request):
        s = CheckoutSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        orden = services.crear_orden_desde_carrito(request.user, **s.validated_data)
        return Response(OrdenSerializer(orden, context={"request": request}).data, status=status.HTTP_201_CREATED)


# --------------------------------------------------------------------------- #
# RF3 - Órdenes de compra
# --------------------------------------------------------------------------- #
@extend_schema_view(
    list=extend_schema(tags=["Órdenes"], summary="Listar órdenes (LimitOffset, 50 por defecto)"),
    retrieve=extend_schema(tags=["Órdenes"], summary="Detalle (propietario o admin)"),
    create=extend_schema(tags=["Órdenes"], summary="Crear orden desde el carrito", request=CheckoutSerializer,
                         responses={201: OrdenSerializer}),
    partial_update=extend_schema(
        tags=["Órdenes"], summary="Actualizar estado (admin/vendedor)", request=OrdenEstadoSerializer,
        examples=[OpenApiExample("Marcar enviada", value={"estado": "enviada"}, request_only=True)],
    ),
)
class OrdenViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                   mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = OrdenSerializer
    filterset_class = OrdenFilter
    ordering_fields = ["fecha_creacion", "total", "estado"]
    ordering = ["-fecha_creacion"]
    search_fields = ["numero_seguimiento", "items__nombre_producto"]
    pagination_class = OrdenLimitOffsetPagination
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = Orden.objects.select_related("usuario").prefetch_related("items")
        user = self.request.user
        if getattr(self, "swagger_fake_view", False) or not user.is_authenticated:
            return qs.none()
        if user.es_admin:
            return qs
        if user.es_vendedor:
            return qs.filter(Q(usuario=user) | Q(items__vendedor=user)).distinct()
        return qs.filter(usuario=user)

    def get_permissions(self):
        if self.action == "partial_update":
            return [PuedeActualizarOrden()]
        if self.action == "resumen":
            return [EsAdministrador()]
        return [permissions.IsAuthenticated(), EsPropietarioOAdmin()]

    def get_throttles(self):
        if self.action == "create":
            return [t() for t in BASE_THROTTLES + [CheckoutRateThrottle]]
        return super().get_throttles()

    def get_serializer_class(self):
        if self.action == "partial_update":
            return OrdenEstadoSerializer
        if self.action == "create":
            return CheckoutSerializer
        return OrdenSerializer

    def create(self, request, *args, **kwargs):
        s = CheckoutSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        orden = services.crear_orden_desde_carrito(request.user, **s.validated_data)
        return Response(OrdenSerializer(orden, context={"request": request}).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        orden = self.get_object()
        s = OrdenEstadoSerializer(orden, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(OrdenSerializer(orden, context={"request": request}).data)

    @extend_schema(tags=["Órdenes"], summary="Cancelar orden (solo si está pendiente)", request=None,
                   responses={200: OrdenSerializer, 400: OpenApiResponse(description="La orden no está pendiente")})
    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        orden = self.get_object()
        if orden.usuario_id != request.user.id and not request.user.es_admin:
            return Response({"detail": "Solo el comprador puede cancelar la orden."}, status=status.HTTP_403_FORBIDDEN)
        services.cancelar_orden(orden)
        return Response(OrdenSerializer(orden, context={"request": request}).data)

    @extend_schema(tags=["Órdenes"], summary="Órdenes del usuario autenticado")
    @action(detail=False, methods=["get"], url_path="mis-ordenes")
    def mis_ordenes(self, request):
        qs = self.filter_queryset(Orden.objects.filter(usuario=request.user).prefetch_related("items"))
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(OrdenSerializer(page, many=True, context={"request": request}).data)

    @extend_schema(tags=["Órdenes"], summary="Reporte de ventas (solo admin)",
                   responses=OpenApiResponse(description="Totales por estado y ventas acumuladas"))
    @action(detail=False, methods=["get"])
    def resumen(self, request):
        por_estado = Orden.objects.values("estado").annotate(cantidad=Count("id"), total=Sum("total")).order_by("estado")
        vendidas = Orden.objects.exclude(estado=Orden.Estado.CANCELADA)
        return Response({
            "ordenes": Orden.objects.count(),
            "ventas_totales": vendidas.aggregate(t=Sum("total"))["t"] or 0,
            "ticket_promedio": vendidas.aggregate(t=Avg("total"))["t"] or 0,
            "por_estado": list(por_estado),
        })


# --------------------------------------------------------------------------- #
# RF4 - Reseñas
# --------------------------------------------------------------------------- #
@extend_schema_view(
    list=extend_schema(tags=["Reseñas"], summary="Listar reseñas (público)"),
    retrieve=extend_schema(tags=["Reseñas"]),
    create=extend_schema(
        tags=["Reseñas"], summary="Crear reseña (comprador verificado)",
        examples=[OpenApiExample("Reseña", request_only=True, value={
            "producto": 3, "calificacion": 5, "titulo": "Excelente",
            "comentario": "Llegó en 3 días a Huancayo y funciona perfecto."})],
    ),
    update=extend_schema(tags=["Reseñas"]), partial_update=extend_schema(tags=["Reseñas"]),
    destroy=extend_schema(tags=["Reseñas"], summary="Eliminar reseña (propia o admin)"),
)
class ResenaViewSet(viewsets.ModelViewSet):
    queryset = Resena.objects.select_related("usuario", "producto")
    serializer_class = ResenaSerializer
    filterset_class = ResenaFilter
    ordering_fields = ["fecha_creacion", "calificacion"]
    ordering = ["-fecha_creacion"]
    search_fields = ["titulo", "comentario", "producto__nombre"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.AllowAny()]
        if self.action == "create":
            return [permissions.IsAuthenticated(), EsCompradorVerificado()]
        return [permissions.IsAuthenticated(), IsOwnerOrReadOnly()]

    def perform_create(self, serializer):
        serializer.save(usuario=self.request.user)


# --------------------------------------------------------------------------- #
# Usuarios / perfil
# --------------------------------------------------------------------------- #
@extend_schema_view(
    list=extend_schema(tags=["Usuarios"], summary="Listar usuarios (solo admin)"),
    retrieve=extend_schema(tags=["Usuarios"], summary="Perfil público (vendedores)"),
)
class UsuarioViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Usuario.objects.order_by("id")
    filterset_fields = ["rol"]
    search_fields = ["username", "first_name", "last_name", "nombre_tienda"]

    def get_permissions(self):
        if self.action == "list":
            return [EsAdministrador()]
        if self.action == "perfil":
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    def get_serializer_class(self):
        return UsuarioPerfilSerializer if self.action in ("list", "perfil") else UsuarioPublicoSerializer

    @extend_schema(tags=["Usuarios"], summary="Ver / actualizar mi perfil", request=UsuarioPerfilSerializer,
                   responses=UsuarioPerfilSerializer)
    @action(detail=False, methods=["get", "patch"])
    def perfil(self, request):
        if request.method == "PATCH":
            s = UsuarioPerfilSerializer(request.user, data=request.data, partial=True)
            s.is_valid(raise_exception=True)
            s.save()
            return Response(s.data)
        return Response(UsuarioPerfilSerializer(request.user).data)


# --------------------------------------------------------------------------- #
# RF5 - Autenticación
# --------------------------------------------------------------------------- #
def _respuesta_token(usuario):
    token, creado = Token.objects.get_or_create(user=usuario)
    expira = token.created + timedelta(hours=settings.TOKEN_TTL_HORAS)
    if not creado and timezone.now() > expira:
        token.delete()
        token = Token.objects.create(user=usuario)
        expira = token.created + timedelta(hours=settings.TOKEN_TTL_HORAS)
    return {"token": token.key, "expira": expira, "usuario": UsuarioPerfilSerializer(usuario).data}


@extend_schema(tags=["Autenticación"], summary="Obtener token DRF (login)", request=LoginSerializer,
               responses={200: OpenApiResponse(description="token, expira y datos del usuario")},
               examples=[OpenApiExample("Cliente", value={"username": "cliente1", "password": "Tecno2026!"}, request_only=True)])
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def obtener_token(request):
    s = LoginSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    usuario = authenticate(request, **s.validated_data)
    if not usuario:
        return Response({"detail": "Usuario o contraseña incorrectos."}, status=status.HTTP_400_BAD_REQUEST)
    return Response(_respuesta_token(usuario))


@extend_schema(tags=["Autenticación"], summary="Registro de clientes", request=RegistroSerializer,
               responses={201: OpenApiResponse(description="token y usuario creado")})
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def registro(request):
    s = RegistroSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    return Response(_respuesta_token(s.save()), status=status.HTTP_201_CREATED)


@extend_schema(tags=["Autenticación"], summary="Cerrar sesión (revoca el token)", request=None, responses={204: None})
@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def cerrar_sesion(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- #
# Webhooks para sistemas externos (pasarelas de pago / logística)
# --------------------------------------------------------------------------- #
@extend_schema(
    tags=["Webhooks"], summary="Webhook de pasarela de pago (Culqi, MercadoPago, Niubiz)",
    request=WebhookPagoSerializer, responses={200: OrdenSerializer, 403: OpenApiResponse(description="Firma inválida")},
    parameters=[OpenApiParameter("X-Webhook-Secret", str, OpenApiParameter.HEADER, required=True)],
    examples=[OpenApiExample("Pago aprobado", request_only=True,
                             value={"orden_id": 12, "estado": "aprobado", "referencia": "chr_live_123", "pasarela": "culqi"})],
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([FirmaWebhookValida])
@throttle_classes([])
def webhook_pagos(request):
    s = WebhookPagoSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    orden = get_object_or_404(Orden, pk=s.validated_data["orden_id"])
    nuevo = Orden.Estado.PAGADA if s.validated_data["estado"] == "aprobado" else Orden.Estado.CANCELADA
    if nuevo == Orden.Estado.CANCELADA:
        services.cancelar_orden(orden)
    elif orden.puede_cambiar_a(nuevo):
        orden.estado = nuevo
        orden.save(update_fields=["estado"])
    else:
        return Response({"detail": f"La orden está en estado {orden.estado}."}, status=status.HTTP_409_CONFLICT)
    return Response(OrdenSerializer(orden, context={"request": request}).data)


@extend_schema(
    tags=["Webhooks"], summary="Webhook de logística (Olva Courier, Shalom)",
    request=WebhookLogisticaSerializer, responses={200: OrdenSerializer},
    parameters=[OpenApiParameter("X-Webhook-Secret", str, OpenApiParameter.HEADER, required=True)],
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([FirmaWebhookValida])
@throttle_classes([])
def webhook_logistica(request):
    s = WebhookLogisticaSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    orden = get_object_or_404(Orden, pk=s.validated_data["orden_id"])
    nuevo = Orden.Estado.ENVIADA if s.validated_data["evento"] == "en_transito" else Orden.Estado.ENTREGADA
    if not orden.puede_cambiar_a(nuevo):
        return Response({"detail": f"Transición no permitida: {orden.estado} → {nuevo}."}, status=status.HTTP_409_CONFLICT)
    orden.estado = nuevo
    if nuevo == Orden.Estado.ENVIADA:
        orden.generar_seguimiento()
    orden.save(update_fields=["estado", "numero_seguimiento"])
    return Response(OrdenSerializer(orden, context={"request": request}).data)
