"""Tests unitarios de la API de la Biblioteca (python manage.py test)."""
from datetime import timedelta

from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Autor, Libro, Prestamo, Usuario


class BaseAPITest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.autor = Autor.objects.create(nombre="Robert C. Martin", nacionalidad="Estadounidense")
        cls.libros = [
            Libro.objects.create(
                isbn=f"97801323508{i:02d}", titulo=f"Libro {i}", autor=cls.autor, editorial="Pearson",
                anio=2000 + i, categoria="ingenieria" if i % 2 else "literatura", stock=i % 3, estante="A-1",
            )
            for i in range(25)
        ]
        cls.admin = Usuario.objects.create_user("admin", password="x", tipo="admin", is_staff=True, is_superuser=True)
        cls.biblio = Usuario.objects.create_user("biblio", password="x", tipo="bibliotecario")
        cls.est = Usuario.objects.create_user("est", password="x", tipo="estudiante", first_name="Ana")
        cls.otro = Usuario.objects.create_user("otro", password="x", tipo="estudiante")
        cls.docente = Usuario.objects.create_user("doc", password="x", tipo="docente")

    def setUp(self):
        cache.clear()  # reinicia contadores de throttling

    def auth(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")


class LibroTests(BaseAPITest):
    def test_listado_publico_paginado_20(self):
        r = self.client.get(reverse("libro-list"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["count"], 25)
        self.assertEqual(len(r.data["results"]), 20)
        libro = r.data["results"][0]
        self.assertIn("url", libro)                  # HATEOAS
        self.assertEqual(libro["autor"]["nombre"], "Robert C. Martin")  # nested
        self.assertIn("disponible", libro)           # campo calculado

    def test_filtros_categoria_anio_disponible_y_ordering(self):
        r = self.client.get(reverse("libro-list"), {"categoria": "ingenieria", "año__gte": 2020,
                                                    "disponible": "true", "ordering": "-año"})
        anios = [l["año"] for l in r.data["results"]]
        self.assertTrue(all(a >= 2020 for a in anios))
        self.assertEqual(anios, sorted(anios, reverse=True))
        self.assertTrue(all(l["disponible"] and l["categoria"] == "ingenieria" for l in r.data["results"]))

    def test_busqueda(self):
        r = self.client.get(reverse("libro-list"), {"search": "Libro 1"})
        self.assertGreater(r.data["count"], 0)

    def test_estudiante_no_puede_crear(self):
        self.auth(self.est)
        r = self.client.post(reverse("libro-list"), {"titulo": "X"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_bibliotecario_crea_y_no_elimina(self):
        self.auth(self.biblio)
        datos = {"isbn": "9780262033848", "titulo": "Introduction to Algorithms", "autor_id": self.autor.id,
                 "editorial": "MIT Press", "año": 2009, "categoria": "computacion", "stock": 3,
                 "piso": 2, "estante": "CMP-01"}
        r = self.client.post(reverse("libro-list"), datos, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.delete(reverse("libro-detail", args=[r.data["id"]]))
        self.assertEqual(r.status_code, 403)

    def test_admin_elimina(self):
        self.auth(self.admin)
        r = self.client.delete(reverse("libro-detail", args=[self.libros[0].id]))
        self.assertEqual(r.status_code, 204)

    def test_detalle_incluye_links(self):
        r = self.client.get(reverse("libro-detail", args=[self.libros[1].id]))
        self.assertIn("_links", r.data)
        self.assertIn("reservar", r.data["_links"])


class PrestamoTests(BaseAPITest):
    def crear_prestamo(self, usuario, libro):
        return self.client.post(reverse("prestamo-list"), {"usuario_id": usuario.id, "libro_id": libro.id}, format="json")

    def test_bibliotecario_registra_prestamo_y_descuenta_stock(self):
        self.auth(self.biblio)
        libro = self.libros[2]  # stock 2
        r = self.crear_prestamo(self.est, libro)
        self.assertEqual(r.status_code, 201, r.data)
        libro.refresh_from_db()
        self.assertEqual(libro.stock, 1)
        self.assertEqual(r.data["dias_restantes"], 14)
        self.assertEqual(r.data["multa"], "0.00")

    def test_estudiante_no_registra_prestamos(self):
        self.auth(self.est)
        self.assertEqual(self.crear_prestamo(self.est, self.libros[2]).status_code, 403)

    def test_libro_sin_stock(self):
        self.auth(self.biblio)
        r = self.crear_prestamo(self.est, self.libros[0])  # stock 0
        self.assertEqual(r.status_code, 400)
        self.assertIn("libro_id", r.data)

    def test_limite_5_prestamos(self):
        for libro in [l for l in self.libros if l.stock > 0][:5]:
            Prestamo.objects.create(usuario=self.est, libro=libro)
        self.auth(self.biblio)
        r = self.crear_prestamo(self.est, self.libros[5])
        self.assertEqual(r.status_code, 403)
        self.assertIn("5 préstamos", str(r.data["detail"]))

    def test_devolver_con_multa(self):
        hoy = timezone.localdate()
        p = Prestamo.objects.create(usuario=self.est, libro=self.libros[1],
                                    fecha_prestamo=hoy - timedelta(days=20), fecha_devolucion=hoy - timedelta(days=3))
        self.auth(self.biblio)
        r = self.client.post(reverse("prestamo-devolver", args=[p.id]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["estado"], "devuelto")
        self.assertEqual(r.data["multa"], "6.00")  # 3 días x S/ 2.00

    def test_vencidos_y_visibilidad(self):
        hoy = timezone.localdate()
        Prestamo.objects.create(usuario=self.est, libro=self.libros[1],
                                fecha_prestamo=hoy - timedelta(days=20), fecha_devolucion=hoy - timedelta(days=1))
        Prestamo.objects.create(usuario=self.otro, libro=self.libros[2])
        self.auth(self.biblio)
        r = self.client.get(reverse("prestamo-vencidos"))
        self.assertEqual(r.data["count"], 1)
        self.auth(self.est)  # el estudiante solo ve sus préstamos
        r = self.client.get(reverse("prestamo-list"))
        self.assertEqual(r.data["count"], 1)


class UsuarioTests(BaseAPITest):
    def test_listado_solo_admin(self):
        self.auth(self.est)
        self.assertEqual(self.client.get(reverse("usuario-list")).status_code, 403)
        self.auth(self.admin)
        self.assertEqual(self.client.get(reverse("usuario-list")).status_code, 200)

    def test_vista_privada_y_publica(self):
        self.auth(self.est)
        propio = self.client.get(reverse("usuario-detail", args=[self.est.id])).data
        ajeno = self.client.get(reverse("usuario-detail", args=[self.otro.id])).data
        self.assertIn("email", propio)
        self.assertIn("prestamos_activos", propio)
        self.assertNotIn("email", ajeno)
        self.assertEqual(set(ajeno), {"id", "nombre", "tipo", "tipo_display", "carrera"})

    def test_perfil(self):
        self.auth(self.est)
        r = self.client.get(reverse("usuario-perfil"))
        self.assertEqual(r.data["username"], "est")


class AuthYThrottlingTests(BaseAPITest):
    def test_login_token(self):
        r = self.client.post(reverse("auth-token"), {"username": "est", "password": "x"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("token", r.data)

    def test_token_expirado(self):
        token = Token.objects.create(user=self.est)
        Token.objects.filter(pk=token.pk).update(created=timezone.now() - timedelta(days=3))
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual(self.client.get(reverse("usuario-perfil")).status_code, 401)

    def test_burst_throttle_429(self):
        codigos = [self.client.get(reverse("libro-list")).status_code for _ in range(21)]
        self.assertEqual(codigos[-1], 429)

    def test_docente_reserva(self):
        self.auth(self.docente)
        r = self.client.post(reverse("libro-reservar", args=[self.libros[3].id]))
        self.assertEqual(r.status_code, 201)
        self.auth(self.est)
        self.assertEqual(self.client.post(reverse("libro-reservar", args=[self.libros[3].id])).status_code, 403)

    @override_settings(CORS_ALLOWED_ORIGINS=["https://campus.uncp.edu.pe"])
    def test_cors_origen_permitido(self):
        r = self.client.get(reverse("libro-list"), HTTP_ORIGIN="https://campus.uncp.edu.pe")
        self.assertEqual(r["Access-Control-Allow-Origin"], "https://campus.uncp.edu.pe")
        self.assertEqual(r["Access-Control-Allow-Credentials"], "true")
