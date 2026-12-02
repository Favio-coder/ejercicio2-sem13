"""Modelos de dominio de TecnoMarket Perú (e-commerce + marketplace)."""
import secrets
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

DOS_DECIMALES = Decimal("0.01")
IGV = Decimal(str(settings.IGV))


def redondear(valor) -> Decimal:
    return Decimal(valor).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)


class Usuario(AbstractUser):
    """Actores: administrador (owner), vendedor (marketplace) y cliente."""

    class Rol(models.TextChoices):
        ADMIN = "admin", "Administrador"
        VENDEDOR = "vendedor", "Vendedor"
        CLIENTE = "cliente", "Cliente"

    rol = models.CharField(max_length=10, choices=Rol.choices, default=Rol.CLIENTE)
    telefono = models.CharField(max_length=15, blank=True)
    direccion = models.CharField(max_length=200, blank=True)
    distrito = models.CharField(max_length=80, blank=True)
    nombre_tienda = models.CharField(max_length=100, blank=True, help_text="Solo vendedores")
    puntos = models.PositiveIntegerField(default=0, help_text="Programa de fidelidad")

    @property
    def es_admin(self):
        return self.is_superuser or self.rol == self.Rol.ADMIN

    @property
    def es_vendedor(self):
        return self.rol == self.Rol.VENDEDOR


class Categoria(models.Model):
    nombre = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(unique=True)
    descripcion = models.TextField(blank=True)
    imagen = models.URLField(blank=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "categorías"

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    sku = models.CharField("SKU", max_length=30, unique=True)
    nombre = models.CharField(max_length=150, db_index=True)
    descripcion = models.TextField()
    marca = models.CharField(max_length=60, db_index=True)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="productos")
    vendedor = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="productos")
    precio = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    descuento = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(90)], help_text="Porcentaje de descuento (0-90)"
    )
    stock = models.PositiveIntegerField(default=0)
    especificaciones = models.JSONField(default=dict, blank=True)
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-fecha_creacion"]

    def __str__(self):
        return f"{self.nombre} ({self.sku})"

    @property
    def precio_con_descuento(self):
        return redondear(self.precio * (Decimal(100 - self.descuento) / 100))

    @property
    def disponible(self):
        return self.stock > 0


class ImagenProducto(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="imagenes")
    url = models.URLField()
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden"]


class Cupon(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    porcentaje = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(50)])
    activo = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.codigo} (-{self.porcentaje}%)"


class Carrito(models.Model):
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="carritos")
    activo = models.BooleanField(default=True)
    cupon = models.ForeignKey(Cupon, on_delete=models.SET_NULL, null=True, blank=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Validación: un usuario no puede tener más de 1 carrito activo
            models.UniqueConstraint(fields=["usuario"], condition=Q(activo=True), name="un_carrito_activo_por_usuario"),
        ]

    # --- cálculos de negocio (precios en S/ con IGV incluido) ---
    @property
    def subtotal(self):
        return redondear(sum((i.subtotal for i in self.items.all()), Decimal("0")))

    @property
    def cantidad_items(self):
        return sum(i.cantidad for i in self.items.all())

    @property
    def descuento_cupon(self):
        return redondear(self.subtotal * self.cupon.porcentaje / 100) if self.cupon and self.cupon.activo else Decimal("0.00")

    @property
    def total_con_descuento(self):
        return redondear(self.subtotal - self.descuento_cupon)

    @property
    def impuestos(self):
        """IGV contenido en el total (los precios publicados incluyen IGV)."""
        total = self.total_con_descuento
        return redondear(total - total / (1 + IGV))

    @property
    def total(self):
        return self.total_con_descuento


class ItemCarrito(models.Model):
    carrito = models.ForeignKey(Carrito, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    cantidad = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    class Meta:
        unique_together = [("carrito", "producto")]
        ordering = ["id"]

    @property
    def subtotal(self):
        return redondear(self.producto.precio_con_descuento * self.cantidad)


class Orden(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        PAGADA = "pagada", "Pagada"
        ENVIADA = "enviada", "Enviada"
        ENTREGADA = "entregada", "Entregada"
        CANCELADA = "cancelada", "Cancelada"

    class MetodoPago(models.TextChoices):
        CULQI = "culqi", "Tarjeta (Culqi)"
        MERCADOPAGO = "mercadopago", "MercadoPago"
        NIUBIZ = "niubiz", "Niubiz"
        YAPE = "yape", "Yape / Plin"
        CONTRAENTREGA = "contraentrega", "Pago contra entrega"

    # Transiciones de estado permitidas
    TRANSICIONES = {
        Estado.PENDIENTE: {Estado.PAGADA, Estado.CANCELADA},
        Estado.PAGADA: {Estado.ENVIADA, Estado.CANCELADA},
        Estado.ENVIADA: {Estado.ENTREGADA},
        Estado.ENTREGADA: set(),
        Estado.CANCELADA: set(),
    }

    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="ordenes")
    direccion_envio = models.CharField(max_length=250)
    metodo_pago = models.CharField(max_length=15, choices=MetodoPago.choices)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    descuento = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    impuestos = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    cupon = models.CharField(max_length=20, blank=True)
    numero_seguimiento = models.CharField(max_length=20, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-fecha_creacion"]
        verbose_name_plural = "órdenes"

    def __str__(self):
        return f"Orden #{self.pk} - {self.usuario} ({self.estado})"

    @property
    def tiempo_estimado_entrega(self):
        """Entre 3 y 5 días después de la creación."""
        base = self.fecha_creacion.date()
        return {"desde": base + timedelta(days=3), "hasta": base + timedelta(days=5)}

    def puede_cambiar_a(self, nuevo_estado):
        return nuevo_estado in self.TRANSICIONES.get(self.estado, set())

    def generar_seguimiento(self):
        if not self.numero_seguimiento:
            self.numero_seguimiento = "TM" + secrets.token_hex(5).upper()


class ItemOrden(models.Model):
    """Snapshot del producto al momento de la compra (precio histórico)."""

    orden = models.ForeignKey(Orden, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True, related_name="items_orden")
    vendedor = models.ForeignKey(Usuario, on_delete=models.SET_NULL, null=True, related_name="ventas")
    sku = models.CharField(max_length=30)
    nombre_producto = models.CharField(max_length=150)
    imagen = models.URLField(blank=True)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    cantidad = models.PositiveIntegerField()

    @property
    def subtotal(self):
        return redondear(self.precio_unitario * self.cantidad)


class Resena(models.Model):
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="resenas")
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="resenas")
    calificacion = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    titulo = models.CharField(max_length=100)
    comentario = models.TextField()
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_creacion"]
        unique_together = [("usuario", "producto")]
        verbose_name = "reseña"

    @property
    def es_compra_verificada(self):
        return ItemOrden.objects.filter(
            orden__usuario_id=self.usuario_id, producto_id=self.producto_id
        ).exclude(orden__estado=Orden.Estado.CANCELADA).exists()
