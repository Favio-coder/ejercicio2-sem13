"""
Serializadores de TecnoMarket (RF1-RF4).

Incluye: ModelSerializer, campos calculados, nested serialization,
HyperlinkedRelatedField (vendedor, reseñas) y validaciones de negocio.
"""
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import (
    Carrito,
    Categoria,
    ImagenProducto,
    ItemCarrito,
    ItemOrden,
    Orden,
    Producto,
    Resena,
    Usuario,
)


# --------------------------------------------------------------------------- #
# Usuarios
# --------------------------------------------------------------------------- #
class UsuarioPublicoSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="usuario-detail")
    nombre = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = ["id", "url", "nombre", "rol", "nombre_tienda"]

    def get_nombre(self, obj) -> str:
        return obj.get_full_name() or obj.username


class UsuarioPerfilSerializer(serializers.ModelSerializer):
    rol_display = serializers.CharField(source="get_rol_display", read_only=True)

    class Meta:
        model = Usuario
        fields = ["id", "username", "email", "first_name", "last_name", "telefono", "direccion",
                  "distrito", "rol", "rol_display", "nombre_tienda", "puntos", "date_joined"]
        read_only_fields = ["username", "rol", "puntos", "date_joined"]


class RegistroSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = Usuario
        fields = ["username", "email", "password", "first_name", "last_name", "telefono"]
        extra_kwargs = {"email": {"required": True}}

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        return Usuario.objects.create_user(rol=Usuario.Rol.CLIENTE, **validated_data)


# --------------------------------------------------------------------------- #
# Catálogo (RF1)
# --------------------------------------------------------------------------- #
class CategoriaSerializer(serializers.ModelSerializer):
    total_productos = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Categoria
        fields = ["id", "nombre", "slug", "descripcion", "imagen", "total_productos"]


class ImagenProductoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImagenProducto
        fields = ["url", "orden"]


class ProductoSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="producto-detail")
    categoria = CategoriaSerializer(read_only=True)                                 # nested
    categoria_id = serializers.PrimaryKeyRelatedField(
        queryset=Categoria.objects.all(), source="categoria", write_only=True
    )
    imagenes = ImagenProductoSerializer(many=True, read_only=True)                  # múltiples imágenes
    imagenes_urls = serializers.ListField(
        child=serializers.URLField(), write_only=True, required=False, max_length=8
    )
    precio_con_descuento = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    rating_promedio = serializers.SerializerMethodField()                           # promedio de reseñas
    total_resenas = serializers.IntegerField(read_only=True, required=False)
    disponible = serializers.BooleanField(read_only=True)
    vendedor = serializers.HyperlinkedRelatedField(view_name="usuario-detail", read_only=True)
    tienda = serializers.CharField(source="vendedor.nombre_tienda", read_only=True)
    resenas_url = serializers.HyperlinkedIdentityField(view_name="producto-resenas")

    class Meta:
        model = Producto
        fields = [
            "id", "url", "sku", "nombre", "descripcion", "marca", "categoria", "categoria_id",
            "precio", "descuento", "precio_con_descuento", "stock", "disponible", "imagenes",
            "imagenes_urls", "especificaciones", "rating_promedio", "total_resenas", "vendedor",
            "tienda", "resenas_url", "fecha_creacion",
        ]
        read_only_fields = ["fecha_creacion"]

    def get_rating_promedio(self, obj) -> float | None:
        valor = getattr(obj, "rating_promedio", None)
        return round(float(valor), 1) if valor is not None else None

    def validate_especificaciones(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Las especificaciones deben ser un objeto JSON {clave: valor}.")
        return value

    def validate_sku(self, value):
        return value.strip().upper()

    def create(self, validated_data):
        urls = validated_data.pop("imagenes_urls", [])
        producto = super().create(validated_data)
        ImagenProducto.objects.bulk_create(
            ImagenProducto(producto=producto, url=u, orden=i) for i, u in enumerate(urls)
        )
        return producto

    def update(self, instance, validated_data):
        urls = validated_data.pop("imagenes_urls", None)
        producto = super().update(instance, validated_data)
        if urls is not None:
            producto.imagenes.all().delete()
            ImagenProducto.objects.bulk_create(
                ImagenProducto(producto=producto, url=u, orden=i) for i, u in enumerate(urls)
            )
        return producto


class ProductoDetalleSerializer(ProductoSerializer):
    """Detalle: añade enlaces (HyperlinkedRelatedField) a cada reseña."""

    resenas = serializers.HyperlinkedRelatedField(many=True, read_only=True, view_name="resena-detail")

    class Meta(ProductoSerializer.Meta):
        fields = ProductoSerializer.Meta.fields + ["resenas"]


class ProductoMiniSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="producto-detail")
    imagen = serializers.SerializerMethodField()
    precio_con_descuento = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Producto
        fields = ["id", "url", "sku", "nombre", "marca", "imagen", "precio", "precio_con_descuento", "stock"]

    def get_imagen(self, obj) -> str | None:
        imgs = list(obj.imagenes.all())
        return imgs[0].url if imgs else None


# --------------------------------------------------------------------------- #
# Carrito (RF2)
# --------------------------------------------------------------------------- #
class ItemCarritoSerializer(serializers.ModelSerializer):
    producto = ProductoMiniSerializer(read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = ItemCarrito
        fields = ["id", "producto", "cantidad", "subtotal"]


class CarritoSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True)
    items = ItemCarritoSerializer(many=True, read_only=True)
    cantidad_items = serializers.IntegerField(read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    cupon = serializers.CharField(source="cupon.codigo", read_only=True, default=None)
    descuento_cupon = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total_con_descuento = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    impuestos = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Carrito
        fields = ["id", "usuario", "items", "cantidad_items", "subtotal", "cupon", "descuento_cupon",
                  "total_con_descuento", "impuestos", "total", "actualizado"]


class ItemProductoSerializer(serializers.Serializer):
    producto_id = serializers.PrimaryKeyRelatedField(queryset=Producto.objects.filter(activo=True), source="producto")


class AgregarItemSerializer(ItemProductoSerializer):
    cantidad = serializers.IntegerField(min_value=1, default=1)

    def validate(self, attrs):
        carrito = self.context["carrito"]
        producto = attrs["producto"]
        actual = carrito.items.filter(producto=producto).values_list("cantidad", flat=True).first() or 0
        if actual + attrs["cantidad"] > producto.stock:
            raise serializers.ValidationError(
                {"cantidad": f"Stock insuficiente: solo hay {producto.stock} unidades de {producto.nombre}."}
            )
        return attrs


class ActualizarItemSerializer(ItemProductoSerializer):
    cantidad = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        if attrs["cantidad"] > attrs["producto"].stock:
            raise serializers.ValidationError(
                {"cantidad": f"La cantidad no puede exceder el stock disponible ({attrs['producto'].stock})."}
            )
        return attrs


class CuponSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=20)


class CheckoutSerializer(serializers.Serializer):
    direccion_envio = serializers.CharField(max_length=250)
    metodo_pago = serializers.ChoiceField(choices=Orden.MetodoPago.choices)


# --------------------------------------------------------------------------- #
# Órdenes (RF3)
# --------------------------------------------------------------------------- #
class ItemOrdenSerializer(serializers.ModelSerializer):
    """Snapshot del ítem: precio al momento de compra, no el precio actual."""

    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = ItemOrden
        fields = ["producto", "sku", "nombre_producto", "imagen", "precio_unitario", "cantidad", "subtotal"]


class TiempoEntregaSerializer(serializers.Serializer):
    desde = serializers.DateField()
    hasta = serializers.DateField()


class OrdenSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="orden-detail")
    usuario = serializers.CharField(source="usuario.username", read_only=True)
    items = ItemOrdenSerializer(many=True, read_only=True)
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)
    metodo_pago_display = serializers.CharField(source="get_metodo_pago_display", read_only=True)
    tiempo_estimado_entrega = TiempoEntregaSerializer(read_only=True)

    class Meta:
        model = Orden
        fields = [
            "id", "url", "usuario", "items", "direccion_envio", "metodo_pago", "metodo_pago_display",
            "estado", "estado_display", "subtotal", "descuento", "impuestos", "total", "cupon",
            "numero_seguimiento", "tiempo_estimado_entrega", "fecha_creacion",
        ]
        read_only_fields = ["estado", "subtotal", "descuento", "impuestos", "total", "cupon",
                            "numero_seguimiento", "fecha_creacion"]


class OrdenEstadoSerializer(serializers.ModelSerializer):
    """PATCH /api/ordenes/{id}/ - valida el flujo de estados."""

    class Meta:
        model = Orden
        fields = ["estado", "numero_seguimiento"]
        read_only_fields = ["numero_seguimiento"]

    def validate_estado(self, value):
        if not self.instance.puede_cambiar_a(value):
            raise serializers.ValidationError(
                f"Transición no permitida: {self.instance.estado} → {value}."
            )
        return value

    def update(self, instance, validated_data):
        instance.estado = validated_data["estado"]
        if instance.estado == Orden.Estado.ENVIADA:
            instance.generar_seguimiento()  # número de seguimiento generado al enviar
        instance.save(update_fields=["estado", "numero_seguimiento"])
        return instance


# --------------------------------------------------------------------------- #
# Reseñas (RF4)
# --------------------------------------------------------------------------- #
class ResenaSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="resena-detail")
    usuario = serializers.SerializerMethodField()
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)
    es_compra_verificada = serializers.BooleanField(read_only=True)

    class Meta:
        model = Resena
        fields = ["id", "url", "usuario", "producto", "producto_nombre", "calificacion", "titulo",
                  "comentario", "es_compra_verificada", "fecha_creacion"]
        read_only_fields = ["fecha_creacion"]

    def get_usuario(self, obj) -> str:
        return obj.usuario.get_full_name() or obj.usuario.username

    def validate_calificacion(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError("La calificación debe estar entre 1 y 5.")
        return value

    def validate(self, attrs):
        request = self.context["request"]
        producto = attrs.get("producto")
        if self.instance is None and producto:
            comprado = ItemOrden.objects.filter(orden__usuario=request.user, producto=producto) \
                .exclude(orden__estado=Orden.Estado.CANCELADA).exists()
            if not comprado:
                raise serializers.ValidationError({"producto": "Solo puede reseñar productos que ha comprado."})
            if Resena.objects.filter(usuario=request.user, producto=producto).exists():
                raise serializers.ValidationError({"producto": "Ya publicó una reseña para este producto."})
        return attrs


# --------------------------------------------------------------------------- #
# Autenticación / webhooks
# --------------------------------------------------------------------------- #
class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})


class WebhookPagoSerializer(serializers.Serializer):
    orden_id = serializers.IntegerField()
    estado = serializers.ChoiceField(choices=["aprobado", "rechazado"])
    referencia = serializers.CharField(max_length=60, required=False)
    pasarela = serializers.ChoiceField(choices=["culqi", "mercadopago", "niubiz"], required=False)


class WebhookLogisticaSerializer(serializers.Serializer):
    orden_id = serializers.IntegerField()
    evento = serializers.ChoiceField(choices=["en_transito", "entregado"])
    courier = serializers.ChoiceField(choices=["olva", "shalom"], required=False)
