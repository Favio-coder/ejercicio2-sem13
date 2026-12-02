"""
ViewSets de la API (RF1-RF5).

Cada ViewSet usa querysets optimizados (select_related / prefetch_related /
annotate), permisos por acción y acciones personalizadas con @action.
"""
from datetime import timedelta

from django.contrib.auth import authenticate
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import render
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
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.response import Response
from django.conf import settings

from .filters import LibroFilter, PrestamoFilter
from .models import Autor, Libro, Prestamo, Reserva, SolicitudAdquisicion, Usuario
from .pagination import CatalogoPagination, PrestamoLimitOffsetPagination
from .permissions import (
    EsAdministrador,
    EsBibliotecarioOAdmin,
    EsDocenteOInvestigador,
    EsPropietarioOAdmin,
    IsOwnerOrReadOnly,
    PuedeCrearPrestamo,
)
from .serializers import (
    AutorSerializer,
    LibroDetalleSerializer,
    LibroSerializer,
    LoginSerializer,
    PrestamoSerializer,
    ReservaSerializer,
    SolicitudAdquisicionSerializer,
    TokenRespuestaSerializer,
    UsuarioAdminSerializer,
    UsuarioPrivadoSerializer,
    UsuarioPublicoSerializer,
)
from .throttles import AnonRateThrottleConLog, BurstRateThrottle, UserRateThrottleConLog

CATALOGO_THROTTLES = [AnonRateThrottleConLog, UserRateThrottleConLog, BurstRateThrottle]

EJEMPLO_LIBRO = {
    "isbn": "9780132350884",
    "titulo": "Clean Code",
    "autor_id": 1,
    "editorial": "Prentice Hall",
    "año": 2008,
    "categoria": "ingenieria",
    "stock": 4,
    "piso": 2,
    "estante": "ING-03",
    "portada_url": "https://covers.openlibrary.org/b/id/8065615-L.jpg",
}


# --------------------------------------------------------------------------- #
# Frontend (SPA que consume la API)
# --------------------------------------------------------------------------- #
def inicio(request):
    return render(request, "biblioteca/index.html")


# --------------------------------------------------------------------------- #
# RF1 - Libros
# --------------------------------------------------------------------------- #
@extend_schema_view(
    list=extend_schema(
        tags=["Libros"],
        summary="Listar catálogo (20 por página)",
        description="Catálogo público con filtros `categoria`, `año__gte`, `disponible`, "
        "búsqueda `search` (título/autor/ISBN) y `ordering` (`-año`, `título`, `stock`).",
        parameters=[
            OpenApiParameter("año__gte", int, description="Año de publicación mínimo", examples=[
                OpenApiExample("Desde 2020", value=2020)]),
            OpenApiParameter("ordering", str, description="`-año`, `título`, `-stock`, `editorial`"),
        ],
    ),
    retrieve=extend_schema(tags=["Libros"], summary="Detalle completo de un libro"),
    create=extend_schema(
        tags=["Libros"], summary="Registrar libro (admin/bibliotecario)",
        examples=[OpenApiExample("Nuevo libro", value=EJEMPLO_LIBRO, request_only=True)],
    ),
    update=extend_schema(tags=["Libros"], summary="Actualizar libro (admin/bibliotecario)"),
    partial_update=extend_schema(
        tags=["Libros"], summary="Actualizar parcialmente (admin/bibliotecario)",
        examples=[OpenApiExample("Actualizar stock", value={"stock": 10}, request_only=True)],
    ),
    destroy=extend_schema(tags=["Libros"], summary="Eliminar libro (solo admin)"),
)
class LibroViewSet(viewsets.ModelViewSet):
    """CRUD del catálogo bibliográfico."""

    queryset = Libro.objects.select_related("autor").all()
    filterset_class = LibroFilter
    search_fields = ["titulo", "autor__nombre", "isbn", "editorial"]
    ordering_fields = ["anio", "titulo", "stock", "editorial", "creado"]
    ordering = ["titulo"]
    pagination_class = CatalogoPagination
    throttle_classes = CATALOGO_THROTTLES

    def get_serializer_class(self):
        return LibroDetalleSerializer if self.action == "retrieve" else LibroSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve", "estadisticas"):
            clases = [permissions.AllowAny]                       # catálogo público
        elif self.action == "destroy":
            clases = [permissions.IsAdminUser]                    # operación destructiva: solo admin
        elif self.action == "reservar":
            clases = [EsDocenteOInvestigador]
        else:
            clases = [EsBibliotecarioOAdmin]                      # create / update / partial_update
        return [c() for c in clases]

    @extend_schema(
        tags=["Libros"], summary="Estadísticas del catálogo",
        responses={200: OpenApiResponse(description="Totales por categoría y disponibilidad")},
    )
    @action(detail=False, methods=["get"])
    def estadisticas(self, request):
        qs = Libro.objects.all()
        por_categoria = qs.values("categoria").annotate(total=Count("id")).order_by("categoria")
        etiquetas = dict(Libro.Categoria.choices)
        return Response({
            "total_libros": qs.count(),
            "disponibles": qs.filter(stock__gt=0).count(),
            "ejemplares": sum(qs.values_list("stock", flat=True)),
            "autores": Autor.objects.count(),
            "prestamos_activos": Prestamo.objects.exclude(estado=Prestamo.Estado.DEVUELTO).count(),
            "categorias": [
                {"categoria": c["categoria"], "nombre": etiquetas[c["categoria"]], "total": c["total"]}
                for c in por_categoria
            ],
        })

    @extend_schema(
        tags=["Reservas"], summary="Reservar libro (docente/investigador)", request=None,
        responses={201: ReservaSerializer},
    )
    @action(detail=True, methods=["post"])
    def reservar(self, request, pk=None):
        libro = self.get_object()
        if Reserva.objects.filter(usuario=request.user, libro=libro, estado=Reserva.Estado.PENDIENTE).exists():
            return Response({"detail": "Ya tiene una reserva pendiente para este libro."},
                            status=status.HTTP_400_BAD_REQUEST)
        reserva = Reserva.objects.create(usuario=request.user, libro=libro)
        return Response(ReservaSerializer(reserva, context={"request": request}).data,
                        status=status.HTTP_201_CREATED)


@extend_schema_view(
    list=extend_schema(tags=["Autores"]), retrieve=extend_schema(tags=["Autores"]),
    create=extend_schema(tags=["Autores"]), update=extend_schema(tags=["Autores"]),
    partial_update=extend_schema(tags=["Autores"]), destroy=extend_schema(tags=["Autores"]),
)
class AutorViewSet(viewsets.ModelViewSet):
    queryset = Autor.objects.annotate(total_libros=Count("libros"))
    serializer_class = AutorSerializer
    search_fields = ["nombre", "nacionalidad"]
    filterset_fields = ["nacionalidad"]
    ordering_fields = ["nombre", "total_libros"]
    throttle_classes = CATALOGO_THROTTLES

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.AllowAny()]
        if self.action == "destroy":
            return [permissions.IsAdminUser()]
        return [EsBibliotecarioOAdmin()]


# --------------------------------------------------------------------------- #
# RF2 - Préstamos
# --------------------------------------------------------------------------- #
@extend_schema_view(
    list=extend_schema(tags=["Préstamos"], summary="Listar préstamos (propios, o todos si es personal)"),
    retrieve=extend_schema(tags=["Préstamos"], summary="Detalle de préstamo (propietario o admin)"),
    create=extend_schema(
        tags=["Préstamos"], summary="Registrar nuevo préstamo (bibliotecario/admin)",
        examples=[OpenApiExample(
            "Préstamo de 14 días", request_only=True,
            value={"usuario_id": 5, "libro_id": 12, "fecha_devolucion": "2026-12-16"},
        )],
    ),
    update=extend_schema(tags=["Préstamos"]),
    partial_update=extend_schema(tags=["Préstamos"], summary="Ampliar fecha de devolución"),
    destroy=extend_schema(tags=["Préstamos"], summary="Eliminar préstamo (solo admin)"),
)
class PrestamoViewSet(viewsets.ModelViewSet):
    serializer_class = PrestamoSerializer
    filterset_class = PrestamoFilter
    search_fields = ["libro__titulo", "usuario__username", "usuario__last_name"]
    ordering_fields = ["fecha_prestamo", "fecha_devolucion", "estado"]
    ordering = ["-fecha_prestamo"]
    pagination_class = PrestamoLimitOffsetPagination

    def get_queryset(self):
        Prestamo.objects.marcar_vencidos()  # mantiene el estado 'vencido' al día
        qs = Prestamo.objects.select_related("usuario", "libro", "libro__autor")
        user = self.request.user
        if not user.is_authenticated:
            return qs.none()
        return qs if user.es_personal else qs.filter(usuario=user)

    def get_permissions(self):
        if self.action == "create":
            clases = [EsBibliotecarioOAdmin, PuedeCrearPrestamo]
        elif self.action in ("update", "partial_update", "devolver", "vencidos"):
            clases = [EsBibliotecarioOAdmin]
        elif self.action == "destroy":
            clases = [EsAdministrador]
        else:
            clases = [permissions.IsAuthenticated, EsPropietarioOAdmin]
        return [c() for c in clases]

    def perform_create(self, serializer):
        serializer.save(registrado_por=self.request.user)

    @extend_schema(
        tags=["Préstamos"], summary="Marcar préstamo como devuelto", request=None,
        responses={200: PrestamoSerializer},
        examples=[OpenApiExample("Respuesta", response_only=True, value={
            "id": 7, "estado": "devuelto", "fecha_entrega": "2026-12-02", "multa": "6.00"})],
    )
    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        prestamo = self.get_object()
        if prestamo.estado == Prestamo.Estado.DEVUELTO:
            return Response({"detail": "El préstamo ya fue devuelto."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            prestamo.multa_pagada = prestamo.multa
            prestamo.fecha_entrega = timezone.localdate()
            prestamo.estado = Prestamo.Estado.DEVUELTO
            prestamo.save(update_fields=["multa_pagada", "fecha_entrega", "estado"])
            libro = Libro.objects.select_for_update().get(pk=prestamo.libro_id)
            libro.stock += 1
            libro.save(update_fields=["stock"])
        prestamo.refresh_from_db()
        return Response(self.get_serializer(prestamo).data)

    @extend_schema(tags=["Préstamos"], summary="Listar préstamos vencidos (LimitOffset)")
    @action(detail=False, methods=["get"])
    def vencidos(self, request):
        qs = self.filter_queryset(self.get_queryset()).filter(estado=Prestamo.Estado.VENCIDO)
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)


# --------------------------------------------------------------------------- #
# RF3 - Usuarios
# --------------------------------------------------------------------------- #
@extend_schema_view(
    list=extend_schema(tags=["Usuarios"], summary="Listar usuarios (solo admin)"),
    retrieve=extend_schema(tags=["Usuarios"], summary="Detalle (privado si es propio o admin; público en otro caso)"),
    create=extend_schema(tags=["Usuarios"], summary="Crear usuario (solo admin)"),
    update=extend_schema(tags=["Usuarios"]),
    partial_update=extend_schema(tags=["Usuarios"], summary="Actualizar datos (propietario o admin)"),
    destroy=extend_schema(tags=["Usuarios"], summary="Eliminar usuario (solo admin)"),
)
class UsuarioViewSet(viewsets.ModelViewSet):
    search_fields = ["username", "first_name", "last_name", "codigo", "carrera"]
    filterset_fields = ["tipo", "carnet_activo"]
    ordering_fields = ["last_name", "date_joined"]
    pagination_class = PrestamoLimitOffsetPagination

    def get_queryset(self):
        return (
            Usuario.objects.annotate(
                num_prestamos_activos=Count("prestamos", filter=~Q(prestamos__estado=Prestamo.Estado.DEVUELTO))
            )
            .prefetch_related("prestamos__libro")
            .order_by("last_name", "first_name")
        )

    def get_permissions(self):
        if self.action in ("list", "create", "destroy"):
            clases = [EsAdministrador]
        elif self.action == "perfil":
            clases = [permissions.IsAuthenticated]
        else:
            clases = [permissions.IsAuthenticated, IsOwnerOrReadOnly]
        return [c() for c in clases]

    def get_serializer_class(self):
        user = self.request.user
        if user.is_authenticated and user.es_admin:
            return UsuarioAdminSerializer
        if self.action in ("retrieve", "update", "partial_update"):
            obj_id = str(self.kwargs.get("pk"))
            return UsuarioPrivadoSerializer if obj_id == str(user.pk) else UsuarioPublicoSerializer
        return UsuarioPrivadoSerializer

    @extend_schema(tags=["Usuarios"], summary="Perfil del usuario autenticado", responses=UsuarioPrivadoSerializer)
    @action(detail=False, methods=["get", "patch"])
    def perfil(self, request):
        usuario = self.get_queryset().get(pk=request.user.pk)
        if request.method == "PATCH":
            serializer = UsuarioPrivadoSerializer(usuario, data=request.data, partial=True,
                                                  context={"request": request})
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(serializer.data)
        return Response(UsuarioPrivadoSerializer(usuario, context={"request": request}).data)


# --------------------------------------------------------------------------- #
# Reservas y solicitudes de adquisición (Docente / Investigador)
# --------------------------------------------------------------------------- #
@extend_schema(tags=["Reservas"])
class ReservaViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin,
                     viewsets.GenericViewSet):
    serializer_class = ReservaSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = Reserva.objects.select_related("usuario", "libro", "libro__autor")
        if getattr(self, "swagger_fake_view", False):  # generación del esquema OpenAPI
            return qs.none()
        return qs if self.request.user.es_personal else qs.filter(usuario=self.request.user)


@extend_schema(tags=["Reservas"])
class SolicitudAdquisicionViewSet(viewsets.ModelViewSet):
    serializer_class = SolicitudAdquisicionSerializer

    def get_permissions(self):
        if self.action == "create":
            return [EsDocenteOInvestigador()]
        if self.action in ("update", "partial_update", "destroy"):
            return [EsAdministrador()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = SolicitudAdquisicion.objects.select_related("usuario")
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        return qs if self.request.user.es_personal else qs.filter(usuario=self.request.user)

    def perform_create(self, serializer):
        serializer.save(usuario=self.request.user)


# --------------------------------------------------------------------------- #
# RF4 - Autenticación por token
# --------------------------------------------------------------------------- #
@extend_schema(
    tags=["Autenticación"], summary="Obtener token (login)",
    request=LoginSerializer, responses={200: TokenRespuestaSerializer, 400: OpenApiResponse(description="Credenciales inválidas")},
    examples=[OpenApiExample("Estudiante", value={"username": "estudiante1", "password": "Biblio2026!"}, request_only=True)],
)
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
@throttle_classes([AnonRateThrottleConLog, BurstRateThrottle])
def obtener_token(request):
    datos = LoginSerializer(data=request.data)
    datos.is_valid(raise_exception=True)
    usuario = authenticate(request, **datos.validated_data)
    if not usuario:
        return Response({"detail": "Usuario o contraseña incorrectos."}, status=status.HTTP_400_BAD_REQUEST)
    token, creado = Token.objects.get_or_create(user=usuario)
    expira = token.created + timedelta(hours=settings.TOKEN_TTL_HORAS)
    if not creado and timezone.now() > expira:  # renueva tokens expirados
        token.delete()
        token = Token.objects.create(user=usuario)
        expira = token.created + timedelta(hours=settings.TOKEN_TTL_HORAS)
    return Response({
        "token": token.key,
        "expira": expira,
        "usuario": UsuarioPublicoSerializer(usuario).data,
    })


@extend_schema(tags=["Autenticación"], summary="Cerrar sesión (revoca el token)", request=None,
               responses={204: None})
@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def cerrar_sesion(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
