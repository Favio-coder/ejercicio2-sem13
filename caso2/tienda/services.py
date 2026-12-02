"""Lógica de negocio reutilizable (checkout, cancelación)."""
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from rest_framework.exceptions import ValidationError

from .models import Carrito, ItemOrden, Orden, Producto, redondear

PUNTOS_POR_SOL = Decimal("0.1")  # 1 punto de fidelidad por cada S/ 10


def carrito_activo(usuario) -> Carrito:
    carrito, _ = Carrito.objects.get_or_create(usuario=usuario, activo=True)
    return carrito


@transaction.atomic
def crear_orden_desde_carrito(usuario, direccion_envio: str, metodo_pago: str) -> Orden:
    """Convierte el carrito activo en una orden (snapshot de precios) y descuenta stock."""
    carrito = Carrito.objects.select_for_update().filter(usuario=usuario, activo=True).first()
    if not carrito or not carrito.items.exists():
        raise ValidationError({"carrito": "El carrito está vacío."})

    items = list(carrito.items.select_related("producto", "producto__vendedor"))
    productos = {p.pk: p for p in Producto.objects.select_for_update().filter(pk__in=[i.producto_id for i in items])}
    for item in items:
        if item.cantidad > productos[item.producto_id].stock:
            raise ValidationError({"stock": f"Stock insuficiente para {item.producto.nombre}."})

    orden = Orden.objects.create(
        usuario=usuario,
        direccion_envio=direccion_envio,
        metodo_pago=metodo_pago,
        subtotal=carrito.subtotal,
        descuento=carrito.descuento_cupon,
        impuestos=carrito.impuestos,
        total=carrito.total,
        cupon=carrito.cupon.codigo if carrito.cupon else "",
    )
    for item in items:
        producto = productos[item.producto_id]
        primera = producto.imagenes.first()
        ItemOrden.objects.create(
            orden=orden, producto=producto, vendedor=producto.vendedor, sku=producto.sku,
            nombre_producto=producto.nombre, imagen=primera.url if primera else "",
            precio_unitario=producto.precio_con_descuento, cantidad=item.cantidad,
        )
        producto.stock -= item.cantidad
        producto.save(update_fields=["stock"])

    carrito.activo = False
    carrito.save(update_fields=["activo"])
    usuario.puntos += int(redondear(orden.total * PUNTOS_POR_SOL))
    usuario.save(update_fields=["puntos"])
    return orden


@transaction.atomic
def cancelar_orden(orden: Orden) -> Orden:
    """Cancela una orden pendiente y devuelve el stock."""
    if orden.estado != Orden.Estado.PENDIENTE:
        raise ValidationError({"estado": "Solo se pueden cancelar órdenes en estado 'pendiente'."})
    for item in orden.items.all():
        if item.producto_id:
            Producto.objects.filter(pk=item.producto_id).update(stock=F("stock") + item.cantidad)
    orden.estado = Orden.Estado.CANCELADA
    orden.save(update_fields=["estado"])
    return orden
