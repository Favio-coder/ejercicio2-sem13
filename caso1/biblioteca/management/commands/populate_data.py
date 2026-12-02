"""
Población automática de datos de prueba realistas (Caso 1).

    python manage.py populate_data            # crea datos si la BD está vacía
    python manage.py populate_data --reset    # borra y vuelve a crear

Genera: 64 libros reales (portadas de Open Library), 60 autores con
nacionalidad y biografía, 14 usuarios (todos los actores) y 36 préstamos
en los estados activo / devuelto / vencido.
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

from biblioteca.models import (
    MULTA_POR_DIA,
    Autor,
    Libro,
    Prestamo,
    Reserva,
    SolicitudAdquisicion,
    Usuario,
)

DATA = Path(__file__).resolve().parents[2] / "data" / "catalogo.json"
PASSWORD_DEMO = "Biblio2026!"

ESTANTES = {
    "ingenieria": (2, "ING"), "computacion": (2, "CMP"), "matematica": (3, "MAT"),
    "fisica": (3, "FIS"), "literatura": (1, "LIT"), "historia": (1, "HIS"),
    "economia": (4, "ECO"), "filosofia": (4, "FIL"),
}

SINOPSIS = {
    "ingenieria": "Obra de referencia en ingeniería de software, recomendada en los cursos de la Facultad de Ingeniería de Sistemas.",
    "computacion": "Texto fundamental de ciencias de la computación utilizado en cursos de pregrado y posgrado.",
    "matematica": "Libro clave de matemática para la formación de ingenieros y científicos.",
    "fisica": "Obra de física y divulgación científica de lectura obligatoria en ciencias básicas.",
    "literatura": "Clásico de la literatura universal e hispanoamericana disponible en sala de lectura.",
    "historia": "Obra de historia y pensamiento social indispensable para comprender el Perú y el mundo.",
    "economia": "Texto de economía de consulta frecuente en la Facultad de Economía.",
    "filosofia": "Obra filosófica fundamental del pensamiento occidental.",
}

USUARIOS = [
    # username, nombre, apellido, tipo, carrera, código
    ("admin", "Rosa", "Huamán Quispe", "admin", "Dirección de Biblioteca", "ADM001"),
    ("bibliotecario1", "Carlos", "Rojas Mendoza", "bibliotecario", "Atención al usuario", "BIB001"),
    ("bibliotecario2", "Lucía", "Paredes Soto", "bibliotecario", "Atención al usuario", "BIB002"),
    ("estudiante1", "Ana", "Lozano Pérez", "estudiante", "Ingeniería de Sistemas", "2021100123"),
    ("estudiante2", "María", "Quispe Ccahuana", "estudiante", "Ingeniería de Sistemas", "2022100456"),
    ("estudiante3", "José", "Ricse Orellana", "estudiante", "Ingeniería Civil", "2021200789"),
    ("estudiante4", "Andrea", "Camarena Lazo", "estudiante", "Economía", "2023300321"),
    ("estudiante5", "Diego", "Poma Huaynate", "estudiante", "Ingeniería Eléctrica", "2020400654"),
    ("estudiante6", "Valeria", "Inga Torres", "estudiante", "Ciencias de la Comunicación", "2022500987"),
    ("estudiante7", "Luis", "Mayta Rivera", "estudiante", "Ingeniería de Minas", "2021600147"),
    ("estudiante8", "Camila", "Baquerizo Ríos", "estudiante", "Antropología", "2023700258"),
    ("docente1", "Jorge", "Zevallos Arias", "docente", "Ingeniería de Sistemas", "DOC101"),
    ("docente2", "Elena", "Cárdenas Vílchez", "docente", "Matemática", "DOC102"),
    ("investigador1", "Raúl", "Meza Gutiérrez", "investigador", "Instituto de Investigación FIS", "INV201"),
]


def isbn13_valido(base12: str) -> str:
    """Calcula el dígito de control de un ISBN-13."""
    suma = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(base12))
    return base12 + str((10 - suma % 10) % 10)


class Command(BaseCommand):
    help = "Genera datos de prueba realistas para la Biblioteca Central UNCP"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Elimina los datos existentes antes de poblar")

    @transaction.atomic
    def handle(self, *args, **opts):
        random.seed(13)
        if opts["reset"]:
            Prestamo.objects.all().delete()
            Reserva.objects.all().delete()
            SolicitudAdquisicion.objects.all().delete()
            Libro.objects.all().delete()
            Autor.objects.all().delete()
            Usuario.objects.all().delete()
            if connection.vendor == "sqlite":  # IDs estables tras regenerar los datos
                with connection.cursor() as cur:
                    cur.execute("DELETE FROM sqlite_sequence")
        elif Libro.objects.exists():
            self.stdout.write(self.style.WARNING("La BD ya tiene datos. Use --reset para regenerarlos."))
            return

        datos = json.loads(DATA.read_text(encoding="utf-8"))

        # ---- Autores ---------------------------------------------------------
        autores = {
            nombre: Autor.objects.create(nombre=nombre, **info)
            for nombre, info in datos["autores"].items()
        }

        # ---- Libros ----------------------------------------------------------
        libros, usados = [], set()
        contador_estante = {}
        for i, item in enumerate(datos["libros"]):
            isbn = item.get("isbn_ol") or isbn13_valido(f"978612{i:06d}")
            if isbn in usados:
                isbn = isbn13_valido(f"978612{i:06d}")
            usados.add(isbn)
            piso, prefijo = ESTANTES[item["categoria"]]
            contador_estante[prefijo] = contador_estante.get(prefijo, 0) + 1
            libros.append(Libro.objects.create(
                isbn=isbn,
                titulo=item["titulo"],
                autor=autores[item["autor"]],
                editorial=item["editorial"],
                anio=item["anio"],
                categoria=item["categoria"],
                stock=random.choice([0, 1, 2, 2, 3, 3, 4, 5, 6, 8]),
                piso=piso,
                estante=f"{prefijo}-{(contador_estante[prefijo] - 1) // 4 + 1:02d}",
                portada_url=item["portada_url"],
                sinopsis=SINOPSIS[item["categoria"]],
            ))

        # ---- Usuarios ---------------------------------------------------------
        usuarios = {}
        for username, nombre, apellido, tipo, carrera, codigo in USUARIOS:
            u = Usuario(
                username=username, first_name=nombre, last_name=apellido, tipo=tipo,
                carrera=carrera, codigo=codigo, email=f"{username}@uncp.edu.pe",
                telefono=f"9{random.randint(10000000, 99999999)}",
                is_staff=(tipo == "admin"), is_superuser=(tipo == "admin"),
            )
            u.set_password("Admin2026!" if tipo == "admin" else PASSWORD_DEMO)
            u.save()
            Token.objects.create(user=u)
            usuarios[username] = u

        lectores = [u for u in usuarios.values() if u.tipo not in ("admin", "bibliotecario")]
        biblios = [usuarios["bibliotecario1"], usuarios["bibliotecario2"]]

        # ---- Préstamos -------------------------------------------------------
        hoy = timezone.localdate()
        plan = (["devuelto"] * 12) + (["activo"] * 16) + (["vencido"] * 8)
        random.shuffle(plan)
        # estudiante1 tiene un historial variado para la demostración
        guiado = [("estudiante1", "activo"), ("estudiante1", "activo"), ("estudiante1", "vencido"),
                  ("estudiante1", "devuelto"), ("estudiante1", "devuelto")]
        asignaciones = guiado + [(None, estado) for estado in plan[len(guiado):]]

        creados = 0
        for username, estado in asignaciones:
            usuario = usuarios[username] if username else random.choice(lectores)
            if estado != "devuelto" and usuario.prestamos_sin_devolver().count() >= 4:
                usuario = min(lectores, key=lambda u: u.prestamos_sin_devolver().count())
            candidatos = [l for l in libros if l.stock > 0 and not usuario.prestamos.filter(libro=l).exists()]
            libro = random.choice(candidatos)

            if estado == "activo":
                inicio = hoy - timedelta(days=random.randint(0, 10))
                fin = inicio + timedelta(days=14)
                entrega, multa = None, Decimal("0")
            elif estado == "vencido":
                inicio = hoy - timedelta(days=random.randint(16, 30))
                fin = inicio + timedelta(days=14)
                entrega, multa = None, Decimal("0")
            else:
                inicio = hoy - timedelta(days=random.randint(25, 90))
                fin = inicio + timedelta(days=14)
                retraso = random.choice([0, 0, 0, 2, 5])
                entrega = fin + timedelta(days=retraso) if retraso else fin - timedelta(days=random.randint(0, 6))
                multa = MULTA_POR_DIA * retraso

            Prestamo.objects.create(
                usuario=usuario, libro=libro, fecha_prestamo=inicio, fecha_devolucion=fin,
                fecha_entrega=entrega, estado=estado, multa_pagada=multa,
                registrado_por=random.choice(biblios),
            )
            if estado != "devuelto":
                libro.stock -= 1
                libro.save(update_fields=["stock"])
            creados += 1

        # ---- Reservas y solicitudes de docentes --------------------------------
        Reserva.objects.create(usuario=usuarios["docente1"], libro=libros[10])
        Reserva.objects.create(usuario=usuarios["investigador1"], libro=libros[18])
        SolicitudAdquisicion.objects.create(
            usuario=usuarios["docente1"], titulo="Designing Data-Intensive Applications",
            autor="Martin Kleppmann", justificacion="Bibliografía del curso de Sistemas Distribuidos.",
        )

        self.stdout.write(self.style.SUCCESS(
            f"OK -> autores: {Autor.objects.count()}, libros: {Libro.objects.count()}, "
            f"usuarios: {Usuario.objects.count()}, préstamos: {creados} "
            f"(activos: {Prestamo.objects.filter(estado='activo').count()}, "
            f"vencidos: {Prestamo.objects.filter(estado='vencido').count()}, "
            f"devueltos: {Prestamo.objects.filter(estado='devuelto').count()})"
        ))
        self.stdout.write(f"Contraseña de usuarios demo: {PASSWORD_DEMO}  (admin: Admin2026!)")
