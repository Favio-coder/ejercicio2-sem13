"""
Población automática de datos de prueba realistas (Caso 2 - TecnoMarket).

    python manage.py populate_data            # crea datos si la BD está vacía
    python manage.py populate_data --reset    # borra y vuelve a crear

Genera: 6 categorías, 105 productos con fotos reales (CDN de DummyJSON),
21 usuarios (admin, 4 vendedores, 16 clientes), 55 órdenes en todos los
estados, más de 100 reseñas de compradores verificados, cupones y carritos.
"""
import json
import random
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token

from tienda.models import (
    IGV,
    Carrito,
    Categoria,
    Cupon,
    ImagenProducto,
    ItemCarrito,
    ItemOrden,
    Orden,
    Producto,
    Resena,
    Usuario,
    redondear,
)

DATA = Path(__file__).resolve().parents[2] / "data" / "productos.json"
PASSWORD_DEMO = "Tecno2026!"

CATEGORIAS = {
    "laptops": ("Laptops", "Ultrabooks, laptops gamer y equipos profesionales para estudiar y trabajar."),
    "smartphones": ("Smartphones", "Celulares de las mejores marcas, nuevos y reacondicionados con garantía."),
    "tablets": ("Tablets", "Tablets para clases virtuales, dibujo digital y entretenimiento."),
    "audio": ("Audio", "Audífonos, parlantes inteligentes y equipos de sonido."),
    "wearables": ("Wearables", "Relojes inteligentes y dispositivos para tu salud y actividad física."),
    "accesorios": ("Accesorios", "Cargadores, fundas, iluminación y accesorios para creadores de contenido."),
}

VENDEDORES = [
    ("tecnomarket", "TecnoMarket Oficial", "Patricia", "Salazar"),
    ("istore", "iStore Lima", "Martín", "Chávez"),
    ("gamerzone", "GamerZone Perú", "Kevin", "Ramos"),
    ("accesoriosexpress", "Accesorios Express", "Milagros", "Flores"),
]

CLIENTES = [
    ("cliente1", "Ana", "Lozano Pérez", "Huancayo"), ("cliente2", "Bruno", "Gutiérrez Ríos", "Miraflores"),
    ("cliente3", "Carla", "Mendoza Vega", "San Isidro"), ("cliente4", "Daniel", "Quispe Mamani", "Arequipa"),
    ("cliente5", "Elena", "Torres Paz", "Surco"), ("cliente6", "Fernando", "Castro León", "Trujillo"),
    ("cliente7", "Gabriela", "Huamán Rojas", "Cusco"), ("cliente8", "Hugo", "Ramírez Silva", "San Borja"),
    ("cliente9", "Irene", "Vargas Ortiz", "Piura"), ("cliente10", "Jorge", "Medina Cruz", "La Molina"),
    ("cliente11", "Karen", "Soto Delgado", "Chiclayo"), ("cliente12", "Luis", "Aguilar Campos", "Jesús María"),
    ("cliente13", "Mónica", "Herrera Núñez", "Ica"), ("cliente14", "Nicolás", "Reyes Salas", "Los Olivos"),
    ("cliente15", "Olga", "Paredes Luna", "Tacna"), ("cliente16", "Pedro", "Cárdenas Vílchez", "Barranco"),
]

RESENAS = {
    5: [("¡Excelente compra!", "Llegó antes de lo esperado y en perfecto estado. Totalmente recomendado."),
        ("Superó mis expectativas", "La calidad es increíble para el precio. El vendedor respondió rápido."),
        ("Lo mejor que he comprado", "Funciona perfecto, original y con boleta. Volveré a comprar.")],
    4: [("Muy bueno", "Buen producto, el envío a provincia tardó un día más pero todo bien."),
        ("Buena relación calidad-precio", "Cumple con lo prometido, solo el empaque llegó algo golpeado."),
        ("Recomendado", "Rinde muy bien en el día a día. Le doy 4 por la demora en la entrega.")],
    3: [("Cumple", "Está bien, aunque esperaba un poco más de batería."),
        ("Regular", "Funciona, pero las instrucciones venían solo en inglés.")],
    2: [("Podría mejorar", "El producto llegó con un detalle estético, soporte me ayudó con el cambio.")],
}


def precio_comercial(valor) -> Decimal:
    """Precio estilo retail peruano: termina en .90"""
    return Decimal(int(valor / 10) * 10 - 1) + Decimal("0.90")


class Command(BaseCommand):
    help = "Genera datos de prueba realistas para TecnoMarket Perú"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Elimina los datos existentes antes de poblar")

    @transaction.atomic
    def handle(self, *args, **opts):
        random.seed(2026)
        if opts["reset"]:
            for modelo in (Resena, ItemOrden, Orden, ItemCarrito, Carrito, ImagenProducto, Producto, Categoria, Cupon):
                modelo.objects.all().delete()
            Usuario.objects.all().delete()
            if connection.vendor == "sqlite":  # IDs estables tras regenerar los datos
                with connection.cursor() as cur:
                    cur.execute("DELETE FROM sqlite_sequence")
        elif Producto.objects.exists():
            self.stdout.write(self.style.WARNING("La BD ya tiene datos. Use --reset para regenerarlos."))
            return

        datos = json.loads(DATA.read_text(encoding="utf-8"))
        ahora = timezone.now()

        # ---- Usuarios ---------------------------------------------------------
        admin = Usuario.objects.create_superuser(
            "admin", "admin@tecnomarket.pe", "Admin2026!", rol=Usuario.Rol.ADMIN,
            first_name="Valeria", last_name="Núñez (CTO)",
        )
        vendedores = {}
        for username, tienda, nombre, apellido in VENDEDORES:
            v = Usuario.objects.create_user(
                username, f"{username}@tecnomarket.pe", PASSWORD_DEMO, rol=Usuario.Rol.VENDEDOR,
                nombre_tienda=tienda, first_name=nombre, last_name=apellido, telefono="014567890",
            )
            vendedores[username] = v
        clientes = []
        for username, nombre, apellido, distrito in CLIENTES:
            clientes.append(Usuario.objects.create_user(
                username, f"{username}@correo.pe", PASSWORD_DEMO, rol=Usuario.Rol.CLIENTE,
                first_name=nombre, last_name=apellido, distrito=distrito,
                direccion=f"Jr. {random.choice(['Puno', 'Ayacucho', 'Lima', 'Junín', 'Arequipa'])} {random.randint(100, 1500)}, {distrito}",
                telefono=f"9{random.randint(10000000, 99999999)}",
            ))
        for u in Usuario.objects.all():
            Token.objects.create(user=u)

        # ---- Categorías y productos ---------------------------------------------
        categorias = {}
        for slug, (nombre, desc) in CATEGORIAS.items():
            imagen = next(p["imagenes"][0] for p in datos if p["categoria"] == slug)
            categorias[slug] = Categoria.objects.create(nombre=nombre, slug=slug, descripcion=desc, imagen=imagen)

        productos = []
        for i, p in enumerate(datos, start=1):
            if p["marca"] == "Apple":
                vendedor = vendedores["istore"]
            elif p["categoria"] == "laptops":
                vendedor = vendedores["gamerzone"]
            elif p["categoria"] in ("smartphones", "tablets"):
                vendedor = vendedores["tecnomarket"]
            else:
                vendedor = vendedores["accesoriosexpress"]
            specs = dict(p["especificaciones"])
            if p["variante"] not in ("Estándar",):
                specs["variante"] = p["variante"]
            specs["garantia"] = "12 meses" if "Reacondicionado" not in p["nombre"] else "6 meses"
            prod = Producto.objects.create(
                sku=f"TM-{p['categoria'][:3].upper()}-{p['marca'][:3].upper()}-{i:03d}",
                nombre=p["nombre"], descripcion=p["descripcion"], marca=p["marca"],
                categoria=categorias[p["categoria"]], vendedor=vendedor,
                precio=precio_comercial(p["precio_pen"]),
                descuento=random.choice([0, 0, 0, 5, 10, 10, 15, 20, 25]),
                stock=random.choice([0, 3, 5, 8, 12, 15, 20, 25, 40]),
                especificaciones=specs,
            )
            ImagenProducto.objects.bulk_create(
                ImagenProducto(producto=prod, url=url, orden=n) for n, url in enumerate(p["imagenes"])
            )
            # fechas de publicación escalonadas (para ?ordering=-fecha_creacion)
            Producto.objects.filter(pk=prod.pk).update(fecha_creacion=ahora - timedelta(days=random.randint(1, 120)))
            productos.append(prod)
        for prod in productos:
            prod.refresh_from_db()

        # ---- Cupones ----------------------------------------------------------
        cyber = Cupon.objects.create(codigo="CYBERWOW", porcentaje=15)
        Cupon.objects.create(codigo="BIENVENIDA10", porcentaje=10)
        Cupon.objects.create(codigo="BLACKFRIDAY", porcentaje=20, activo=False)

        # ---- Órdenes ------------------------------------------------------------
        estados = (["entregada"] * 22) + (["enviada"] * 10) + (["pagada"] * 8) + (["pendiente"] * 10) + (["cancelada"] * 5)
        random.shuffle(estados)
        guiadas = [("entregada", clientes[0]), ("enviada", clientes[0]), ("pendiente", clientes[0])]
        plan = guiadas + [(e, random.choice(clientes)) for e in estados]
        metodos = [m for m, _ in Orden.MetodoPago.choices]

        for estado, cliente in plan:
            con_stock = [p for p in productos if p.stock > 2]
            elegidos = random.sample(con_stock, k=random.choice([1, 2, 2, 3, 3]))
            lineas = [(p, random.choice([1, 1, 1, 2])) for p in elegidos]
            subtotal = redondear(sum(p.precio_con_descuento * c for p, c in lineas))
            usa_cupon = random.random() < 0.2
            descuento = redondear(subtotal * cyber.porcentaje / 100) if usa_cupon else Decimal("0.00")
            total = subtotal - descuento
            orden = Orden.objects.create(
                usuario=cliente, direccion_envio=cliente.direccion, metodo_pago=random.choice(metodos),
                estado=estado, subtotal=subtotal, descuento=descuento,
                impuestos=redondear(total - total / (1 + IGV)), total=total,
                cupon=cyber.codigo if usa_cupon else "",
            )
            if estado in ("enviada", "entregada"):
                orden.generar_seguimiento()
                orden.save(update_fields=["numero_seguimiento"])
            dias = {"entregada": (10, 60), "enviada": (2, 6), "pagada": (1, 3), "pendiente": (0, 1), "cancelada": (5, 40)}[estado]
            Orden.objects.filter(pk=orden.pk).update(fecha_creacion=ahora - timedelta(days=random.randint(*dias), hours=random.randint(0, 20)))
            for p, cant in lineas:
                ItemOrden.objects.create(
                    orden=orden, producto=p, vendedor=p.vendedor, sku=p.sku, nombre_producto=p.nombre,
                    imagen=p.imagenes.first().url, precio_unitario=p.precio_con_descuento, cantidad=cant,
                )
                if estado != "cancelada":
                    p.stock -= cant
                    p.save(update_fields=["stock"])
            if estado != "cancelada":
                cliente.puntos += int(total / 10)
                cliente.save(update_fields=["puntos"])

        # ---- Reseñas (solo compradores verificados) --------------------------------
        compras = list(
            ItemOrden.objects.exclude(orden__estado__in=["cancelada", "pendiente"])
            .values_list("orden__usuario_id", "producto_id").distinct()
        )
        random.shuffle(compras)
        for usuario_id, producto_id in compras:
            nota = random.choices([5, 4, 3, 2], weights=[50, 32, 13, 5])[0]
            titulo, comentario = random.choice(RESENAS[nota])
            Resena.objects.get_or_create(
                usuario_id=usuario_id, producto_id=producto_id,
                defaults={"calificacion": nota, "titulo": titulo, "comentario": comentario},
            )
        # reseñas adicionales hasta superar 100 (compras de órdenes pendientes ya registradas)
        if Resena.objects.count() < 105:
            extra = ItemOrden.objects.filter(orden__estado="pendiente").values_list("orden__usuario_id", "producto_id").distinct()
            for usuario_id, producto_id in extra:
                if Resena.objects.count() >= 105:
                    break
                Resena.objects.get_or_create(usuario_id=usuario_id, producto_id=producto_id, defaults={
                    "calificacion": 5, "titulo": "Muy buena atención", "comentario": "Compra fácil y segura."})

        # ---- Carrito activo de demostración ----------------------------------------
        carrito = Carrito.objects.create(usuario=clientes[0])
        for p in [p for p in productos if p.stock > 3][:2]:
            ItemCarrito.objects.create(carrito=carrito, producto=p, cantidad=1)

        self.stdout.write(self.style.SUCCESS(
            f"OK -> categorías: {Categoria.objects.count()}, productos: {Producto.objects.count()}, "
            f"imágenes: {ImagenProducto.objects.count()}, usuarios: {Usuario.objects.count()}, "
            f"órdenes: {Orden.objects.count()}, reseñas: {Resena.objects.count()}, cupones: {Cupon.objects.count()}"
        ))
        self.stdout.write(f"Contraseña de usuarios demo: {PASSWORD_DEMO}  (admin: Admin2026!)")
