"""
Serializadores (RF1, RF2, RF3).

Se aplican: ModelSerializer, campos calculados, serialización anidada (nested),
campos hipervinculados (HATEOAS) y validaciones de negocio.
"""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.reverse import reverse

from .models import (
    LIMITE_PRESTAMOS_ACTIVOS,
    Autor,
    Libro,
    Prestamo,
    Reserva,
    SolicitudAdquisicion,
    Usuario,
)


# --------------------------------------------------------------------------- #
# Autores
# --------------------------------------------------------------------------- #
class AutorSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="autor-detail")
    total_libros = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Autor
        fields = ["id", "url", "nombre", "nacionalidad", "biografia", "total_libros"]


# --------------------------------------------------------------------------- #
# Libros (RF1)
# --------------------------------------------------------------------------- #
class LibroSerializer(serializers.ModelSerializer):
    """Serializador del catálogo con nested author, HATEOAS y campos calculados."""

    url = serializers.HyperlinkedIdentityField(view_name="libro-detail")       # HATEOAS
    autor = AutorSerializer(read_only=True)                                     # Nested serialization
    autor_id = serializers.PrimaryKeyRelatedField(
        queryset=Autor.objects.all(), source="autor", write_only=True
    )
    año = serializers.IntegerField(source="anio", min_value=1400)
    categoria_display = serializers.CharField(source="get_categoria_display", read_only=True)
    disponible = serializers.BooleanField(read_only=True)                       # Campo calculado
    ubicacion = serializers.CharField(read_only=True)                           # "Piso 2 · Estante B-12"

    class Meta:
        model = Libro
        fields = [
            "id", "url", "isbn", "titulo", "autor", "autor_id", "editorial", "año",
            "categoria", "categoria_display", "stock", "disponible", "piso", "estante",
            "ubicacion", "portada_url",
        ]

    def validate_isbn(self, value):
        limpio = value.replace("-", "").strip()
        if not limpio.isdigit() or len(limpio) not in (10, 13):
            raise serializers.ValidationError("El ISBN debe tener 10 o 13 dígitos.")
        return limpio

    def validate_año(self, value):
        if value > timezone.localdate().year:
            raise serializers.ValidationError("El año de publicación no puede ser futuro.")
        return value


class LibroDetalleSerializer(LibroSerializer):
    """Detalle con información completa y enlaces de navegación (HATEOAS)."""

    prestamos_activos = serializers.SerializerMethodField()
    _links = serializers.SerializerMethodField()

    class Meta(LibroSerializer.Meta):
        fields = LibroSerializer.Meta.fields + ["sinopsis", "prestamos_activos", "creado", "_links"]

    def get_prestamos_activos(self, obj) -> int:
        return obj.prestamos.exclude(estado=Prestamo.Estado.DEVUELTO).count()

    def get__links(self, obj) -> dict:
        request = self.context.get("request")
        return {
            "self": reverse("libro-detail", args=[obj.pk], request=request),
            "autor": reverse("autor-detail", args=[obj.autor_id], request=request),
            "coleccion": reverse("libro-list", request=request),
            "misma_categoria": reverse("libro-list", request=request) + f"?categoria={obj.categoria}",
            "reservar": reverse("libro-reservar", args=[obj.pk], request=request),
        }


class LibroResumenSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="libro-detail")
    autor = serializers.CharField(source="autor.nombre", read_only=True)

    class Meta:
        model = Libro
        fields = ["id", "url", "isbn", "titulo", "autor", "portada_url"]


# --------------------------------------------------------------------------- #
# Usuarios (RF3) - serialización diferenciada
# --------------------------------------------------------------------------- #
class UsuarioPublicoSerializer(serializers.ModelSerializer):
    """Vista pública: solo nombre, tipo y carrera."""

    nombre = serializers.CharField(source="nombre_completo", read_only=True)
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = Usuario
        fields = ["id", "nombre", "tipo", "tipo_display", "carrera"]


class PrestamoHistorialSerializer(serializers.ModelSerializer):
    libro = serializers.CharField(source="libro.titulo", read_only=True)
    multa = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)

    class Meta:
        model = Prestamo
        fields = ["id", "libro", "fecha_prestamo", "fecha_devolucion", "fecha_entrega", "estado", "multa"]


class UsuarioPrivadoSerializer(UsuarioPublicoSerializer):
    """Vista privada (propietario / admin): datos de contacto e historial de préstamos."""

    url = serializers.HyperlinkedIdentityField(view_name="usuario-detail")
    prestamos_activos = serializers.SerializerMethodField()           # Campo readonly (count)
    historial_prestamos = PrestamoHistorialSerializer(source="prestamos", many=True, read_only=True)

    class Meta(UsuarioPublicoSerializer.Meta):
        fields = UsuarioPublicoSerializer.Meta.fields + [
            "url", "username", "first_name", "last_name", "email", "telefono", "codigo",
            "carnet_activo", "prestamos_activos", "historial_prestamos",
        ]
        read_only_fields = ["username", "tipo", "codigo", "carnet_activo"]

    def get_prestamos_activos(self, obj) -> int:
        valor = getattr(obj, "num_prestamos_activos", None)
        return valor if valor is not None else obj.prestamos_sin_devolver().count()


class UsuarioAdminSerializer(UsuarioPrivadoSerializer):
    """Usado por el administrador para el CRUD completo de usuarios."""

    password = serializers.CharField(write_only=True, required=False, min_length=8,
                                     style={"input_type": "password"})

    class Meta(UsuarioPrivadoSerializer.Meta):
        fields = UsuarioPrivadoSerializer.Meta.fields + ["password", "is_active"]
        read_only_fields = []

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        usuario = Usuario(**validated_data)
        usuario.set_password(password) if password else usuario.set_unusable_password()
        usuario.save()
        return usuario

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        if password:
            instance.set_password(password)
        return super().update(instance, validated_data)


# --------------------------------------------------------------------------- #
# Préstamos (RF2) - validación de negocio + campos calculados
# --------------------------------------------------------------------------- #
class PrestamoSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="prestamo-detail")
    usuario = UsuarioPublicoSerializer(read_only=True)
    usuario_id = serializers.PrimaryKeyRelatedField(
        queryset=Usuario.objects.all(), source="usuario", write_only=True
    )
    libro = LibroResumenSerializer(read_only=True)
    libro_id = serializers.PrimaryKeyRelatedField(
        queryset=Libro.objects.all(), source="libro", write_only=True
    )
    dias_restantes = serializers.IntegerField(read_only=True)                            # calculado
    multa = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)     # calculado
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)

    class Meta:
        model = Prestamo
        fields = [
            "id", "url", "usuario", "usuario_id", "libro", "libro_id", "fecha_prestamo",
            "fecha_devolucion", "fecha_entrega", "estado", "estado_display",
            "dias_restantes", "multa",
        ]
        read_only_fields = ["fecha_prestamo", "fecha_entrega", "estado"]
        extra_kwargs = {"fecha_devolucion": {"required": False}}

    def validate_fecha_devolucion(self, value):
        hoy = timezone.localdate()
        if value <= hoy:
            raise serializers.ValidationError("La fecha de devolución debe ser posterior a hoy.")
        if value > hoy + timedelta(days=60):
            raise serializers.ValidationError("El plazo máximo de préstamo es de 60 días.")
        return value

    def validate(self, attrs):
        usuario = attrs.get("usuario")
        libro = attrs.get("libro")
        if usuario and usuario.prestamos_sin_devolver().count() >= LIMITE_PRESTAMOS_ACTIVOS:
            raise serializers.ValidationError(
                {"usuario_id": f"El usuario ya tiene {LIMITE_PRESTAMOS_ACTIVOS} préstamos activos."}
            )
        if libro and libro.stock <= 0:
            raise serializers.ValidationError({"libro_id": "El libro no tiene stock disponible."})
        if usuario and libro and usuario.prestamos_sin_devolver().filter(libro=libro).exists():
            raise serializers.ValidationError({"libro_id": "El usuario ya tiene este libro en préstamo."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        # Bloqueo de fila para evitar carreras en el stock
        libro = Libro.objects.select_for_update().get(pk=validated_data["libro"].pk)
        if libro.stock <= 0:
            raise serializers.ValidationError({"libro_id": "El libro no tiene stock disponible."})
        libro.stock -= 1
        libro.save(update_fields=["stock"])
        validated_data["libro"] = libro
        return super().create(validated_data)


# --------------------------------------------------------------------------- #
# Reservas y solicitudes de adquisición (actor Docente / Investigador)
# --------------------------------------------------------------------------- #
class ReservaSerializer(serializers.ModelSerializer):
    libro = LibroResumenSerializer(read_only=True)
    usuario = UsuarioPublicoSerializer(read_only=True)

    class Meta:
        model = Reserva
        fields = ["id", "usuario", "libro", "fecha", "estado"]
        read_only_fields = ["estado"]


class SolicitudAdquisicionSerializer(serializers.ModelSerializer):
    usuario = UsuarioPublicoSerializer(read_only=True)

    class Meta:
        model = SolicitudAdquisicion
        fields = ["id", "usuario", "titulo", "autor", "justificacion", "fecha", "aprobada"]
        read_only_fields = ["aprobada"]


# --------------------------------------------------------------------------- #
# Autenticación
# --------------------------------------------------------------------------- #
class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(style={"input_type": "password"}, write_only=True)


class TokenRespuestaSerializer(serializers.Serializer):
    token = serializers.CharField()
    expira = serializers.DateTimeField()
    usuario = UsuarioPublicoSerializer()
