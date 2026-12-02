"""Tests unitarios de la API TecnoMarket (python manage.py test)."""
from decimal import Decimal

from django.core.cache import cache
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Carrito, Categoria, ImagenProducto, ItemOrden, Orden, Producto, Resena, Usuario


class BaseTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_superuser("admin", "a@a.pe", "x", rol="admin")
        cls.vendedor = Usuario.objects.create_user("vend", password="x", rol="vendedor", nombre_tienda="Tienda X")
        cls.otro_vendedor = Usuario.objects.create_user("vend2", password="x", rol="vendedor")
        cls.cliente = Usuario.objects.create_user("cli", password="x", rol="cliente")
        cls.cliente2 = Usuario.objects.create_user("cli2", password="x", rol="cliente")
        cls.laptops = Categoria.objects.create(nombre="Laptops", slug="laptops")
        cls.phones = Categoria.objects.create(nombre="Smartphones", slug="smartphones")
        cls.productos = []
        for i in range(30):
            p = Producto.objects.create(
                sku=f"SKU-{i:03d}", nombre=f"Laptop Gaming {i}" if i % 2 else f"Phone {i}",
                descripcion="Equipo de prueba", marca="Dell" if i % 3 == 0 else "Samsung",
                categoria=cls.laptops if i % 2 else cls.phones, vendedor=cls.vendedor,
                precio=Decimal(100 * (i + 1)), descuento=10 if i % 5 == 0 else 0, stock=i % 4,
                especificaciones={"ram": "16 GB"},
            )
            ImagenProducto.objects.create(producto=p, url="https://cdn.dummyjson.com/x.webp")
            cls.productos.append(p)

    def setUp(self):
        cache.clear()

    def auth(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def comprar(self, user, producto, cantidad=1):
        self.auth(user)
        self.client.post(reverse("carrito-agregar"), {"producto_id": producto.id, "cantidad": cantidad}, format="json")
        return self.client.post(reverse("carrito-checkout"), {"direccion_envio": "Av. Lima 123", "metodo_pago": "culqi"}, format="json")


class ProductoTests(BaseTest):
    def test_listado_24_por_pagina_con_campos_calculados(self):
        r = self.client.get(reverse("producto-list"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["results"]), 24)
        p = r.data["results"][0]
        for campo in ("precio_con_descuento", "rating_promedio", "disponible", "categoria", "vendedor", "imagenes"):
            self.assertIn(campo, p)
        self.assertEqual(p["categoria"]["slug"] in ("laptops", "smartphones"), True)

    def test_filtros_avanzados(self):
        r = self.client.get(reverse("producto-list"), {"categoria": "laptops", "marca": "dell",
                                                       "precio_min": 500, "precio_max": 2000, "disponible": "true"})
        for p in r.data["results"]:
            self.assertEqual(p["marca"], "Dell")
            self.assertTrue(500 <= float(p["precio"]) <= 2000)
            self.assertTrue(p["disponible"])

    def test_busqueda_y_orden(self):
        r = self.client.get(reverse("producto-list"), {"search": "gaming laptop", "ordering": "-precio"})
        precios = [float(p["precio"]) for p in r.data["results"]]
        self.assertTrue(precios)
        self.assertEqual(precios, sorted(precios, reverse=True))

    def test_precio_con_descuento(self):
        r = self.client.get(reverse("producto-detail", args=[self.productos[0].id]))
        self.assertEqual(r.data["precio_con_descuento"], "90.00")  # 100 - 10%
        self.assertIn("resenas", r.data)

    def test_permisos_crear_editar_eliminar(self):
        datos = {"sku": "nuevo-1", "nombre": "X", "descripcion": "d", "marca": "HP", "categoria_id": self.laptops.id,
                 "precio": "999.90", "stock": 3, "especificaciones": {"ram": "8 GB"}}
        self.auth(self.cliente)
        self.assertEqual(self.client.post(reverse("producto-list"), datos, format="json").status_code, 403)
        self.auth(self.vendedor)
        r = self.client.post(reverse("producto-list"), datos, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["sku"], "NUEVO-1")
        self.auth(self.otro_vendedor)  # no puede editar productos ajenos
        self.assertEqual(self.client.patch(reverse("producto-detail", args=[r.data["id"]]), {"stock": 1}).status_code, 403)
        self.auth(self.vendedor)  # el vendedor no elimina
        self.assertEqual(self.client.delete(reverse("producto-detail", args=[r.data["id"]])).status_code, 403)
        self.auth(self.admin)
        self.assertEqual(self.client.delete(reverse("producto-detail", args=[r.data["id"]])).status_code, 204)


class CarritoOrdenTests(BaseTest):
    def test_flujo_carrito(self):
        self.auth(self.cliente)
        p = self.productos[3]  # stock 3
        r = self.client.post(reverse("carrito-agregar"), {"producto_id": p.id, "cantidad": 2}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["cantidad_items"], 2)
        r = self.client.post(reverse("carrito-agregar"), {"producto_id": p.id, "cantidad": 2}, format="json")
        self.assertEqual(r.status_code, 400)  # excede stock
        r = self.client.post(reverse("carrito-actualizar"), {"producto_id": p.id, "cantidad": 3}, format="json")
        self.assertEqual(r.data["cantidad_items"], 3)
        r = self.client.post(reverse("carrito-eliminar"), {"producto_id": p.id}, format="json")
        self.assertEqual(r.data["cantidad_items"], 0)

    def test_un_solo_carrito_activo(self):
        self.auth(self.cliente)
        self.client.get(reverse("carrito-list"))
        self.client.get(reverse("carrito-list"))
        self.assertEqual(Carrito.objects.filter(usuario=self.cliente, activo=True).count(), 1)

    def test_cupon_y_totales(self):
        from .models import Cupon
        Cupon.objects.create(codigo="CYBERWOW", porcentaje=15)
        self.auth(self.cliente)
        self.client.post(reverse("carrito-agregar"), {"producto_id": self.productos[1].id}, format="json")  # S/ 200
        r = self.client.post(reverse("carrito-cupon"), {"codigo": "cyberwow"}, format="json")
        self.assertEqual(r.data["descuento_cupon"], "30.00")
        self.assertEqual(r.data["total_con_descuento"], "170.00")

    def test_checkout_snapshot_y_stock(self):
        p = self.productos[2]  # stock 2, precio 300
        r = self.comprar(self.cliente, p)
        self.assertEqual(r.status_code, 201, r.data)
        p.refresh_from_db()
        self.assertEqual(p.stock, 1)
        Producto.objects.filter(pk=p.pk).update(precio=Decimal("999"))
        orden = self.client.get(reverse("orden-detail", args=[r.data["id"]])).data
        self.assertEqual(orden["items"][0]["precio_unitario"], "300.00")  # precio histórico
        self.assertIn("desde", orden["tiempo_estimado_entrega"])

    def test_flujo_estados_y_seguimiento(self):
        orden_id = self.comprar(self.cliente, self.productos[1]).data["id"]
        self.auth(self.cliente)  # el cliente no cambia estados
        self.assertEqual(self.client.patch(reverse("orden-detail", args=[orden_id]), {"estado": "pagada"}).status_code, 403)
        self.auth(self.vendedor)  # vendedor del producto sí
        self.assertEqual(self.client.patch(reverse("orden-detail", args=[orden_id]), {"estado": "pagada"}).status_code, 200)
        r = self.client.patch(reverse("orden-detail", args=[orden_id]), {"estado": "enviada"})
        self.assertTrue(r.data["numero_seguimiento"].startswith("TM"))
        r = self.client.patch(reverse("orden-detail", args=[orden_id]), {"estado": "pendiente"})
        self.assertEqual(r.status_code, 400)  # transición inválida

    def test_cancelar_solo_pendiente(self):
        orden_id = self.comprar(self.cliente, self.productos[3]).data["id"]
        r = self.client.post(reverse("orden-cancelar", args=[orden_id]))
        self.assertEqual(r.data["estado"], "cancelada")
        self.assertEqual(self.client.post(reverse("orden-cancelar", args=[orden_id])).status_code, 400)

    def test_mis_ordenes_y_privacidad(self):
        orden_id = self.comprar(self.cliente, self.productos[1]).data["id"]
        self.assertEqual(self.client.get(reverse("orden-mis-ordenes")).data["count"], 1)
        self.auth(self.cliente2)
        self.assertEqual(self.client.get(reverse("orden-detail", args=[orden_id])).status_code, 404)

    def test_checkout_throttle_429(self):
        self.auth(self.cliente)
        codigos = [self.client.post(reverse("carrito-checkout"), {"direccion_envio": "x", "metodo_pago": "yape"},
                                    format="json").status_code for _ in range(11)]
        self.assertEqual(codigos[-1], 429)


class ResenaTests(BaseTest):
    def test_solo_comprador_verificado(self):
        p = self.productos[1]
        self.auth(self.cliente)
        datos = {"producto": p.id, "calificacion": 5, "titulo": "Top", "comentario": "Muy bueno"}
        self.assertEqual(self.client.post(reverse("resena-list"), datos, format="json").status_code, 403)
        self.comprar(self.cliente, p)
        r = self.client.post(reverse("resena-list"), datos, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data["es_compra_verificada"])
        r = self.client.get(reverse("producto-resenas", args=[p.id]))
        self.assertEqual(r.data["count"], 1)

    def test_calificacion_fuera_de_rango(self):
        p = self.productos[1]
        self.comprar(self.cliente, p)
        r = self.client.post(reverse("resena-list"), {"producto": p.id, "calificacion": 7, "titulo": "x", "comentario": "y"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_eliminar_propia_o_admin(self):
        p = self.productos[1]
        self.comprar(self.cliente, p)
        resena = Resena.objects.create(usuario=self.cliente, producto=p, calificacion=4, titulo="a", comentario="b")
        self.auth(self.cliente2)
        self.assertEqual(self.client.delete(reverse("resena-detail", args=[resena.id])).status_code, 403)
        self.auth(self.admin)
        self.assertEqual(self.client.delete(reverse("resena-detail", args=[resena.id])).status_code, 204)


class AuthWebhookTests(BaseTest):
    def test_token_y_jwt(self):
        r = self.client.post(reverse("auth-token"), {"username": "cli", "password": "x"}, format="json")
        self.assertIn("token", r.data)
        r = self.client.post(reverse("jwt-obtener"), {"username": "cli", "password": "x"}, format="json")
        self.assertIn("access", r.data)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        self.assertEqual(self.client.get(reverse("usuario-perfil")).data["username"], "cli")

    def test_registro(self):
        r = self.client.post(reverse("auth-registro"), {"username": "nuevo", "email": "n@n.pe",
                                                        "password": "ClaveSegura#2026"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["usuario"]["rol"], "cliente")

    def test_webhook_pago_con_firma(self):
        orden_id = self.comprar(self.cliente, self.productos[1]).data["id"]
        self.client.credentials()
        url = reverse("webhook-pagos")
        self.assertEqual(self.client.post(url, {"orden_id": orden_id, "estado": "aprobado"}, format="json").status_code, 403)
        r = self.client.post(url, {"orden_id": orden_id, "estado": "aprobado"}, format="json",
                             HTTP_X_WEBHOOK_SECRET="whsec_tecnomarket_dev")
        self.assertEqual(r.data["estado"], "pagada")
        r = self.client.post(reverse("webhook-logistica"), {"orden_id": orden_id, "evento": "en_transito"},
                             format="json", HTTP_X_WEBHOOK_SECRET="whsec_tecnomarket_dev")
        self.assertEqual(r.data["estado"], "enviada")
        self.assertTrue(Orden.objects.get(pk=orden_id).numero_seguimiento)

    def test_anon_throttle_60(self):
        codigos = [self.client.get(reverse("categoria-list")).status_code for _ in range(61)]
        self.assertEqual(codigos[-1], 429)
        self.assertEqual(codigos[-2], 200)
