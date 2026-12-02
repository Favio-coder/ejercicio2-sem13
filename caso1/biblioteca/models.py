"""Modelos de dominio de la Biblioteca Central UNCP."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

MULTA_POR_DIA = Decimal("2.00")      # S/ 2.00 por día de retraso
LIMITE_PRESTAMOS_ACTIVOS = 5         # Máximo de préstamos sin devolver por usuario
DIAS_PRESTAMO = 14                   # Plazo estándar de préstamo


class Usuario(AbstractUser):
    """Usuario de la biblioteca con rol (actor del sistema)."""

    class Tipo(models.TextChoices):
        ADMIN = "admin", "Administrador"
        BIBLIOTECARIO = "bibliotecario", "Bibliotecario"
        ESTUDIANTE = "estudiante", "Estudiante"
        DOCENTE = "docente", "Docente"
        INVESTIGADOR = "investigador", "Investigador"

    tipo = models.CharField(max_length=15, choices=Tipo.choices, default=Tipo.ESTUDIANTE)
    codigo = models.CharField("código universitario", max_length=12, blank=True)
    carrera = models.CharField(max_length=120, blank=True)
    telefono = models.CharField(
        max_length=15, blank=True,
        validators=[RegexValidator(r"^\+?\d{6,15}$", "Teléfono inválido")],
    )
    carnet_activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["last_name", "first_name"]

    @property
    def nombre_completo(self):
        return self.get_full_name() or self.username

    @property
    def es_admin(self):
        return self.is_superuser or self.tipo == self.Tipo.ADMIN

    @property
    def es_personal(self):
        """Administrador o bibliotecario (personal de atención)."""
        return self.es_admin or self.tipo == self.Tipo.BIBLIOTECARIO

    @property
    def tiene_permisos_extendidos(self):
        return self.tipo in (self.Tipo.DOCENTE, self.Tipo.INVESTIGADOR) or self.es_admin

    def prestamos_sin_devolver(self):
        return self.prestamos.exclude(estado=Prestamo.Estado.DEVUELTO)


class Autor(models.Model):
    nombre = models.CharField(max_length=120, unique=True)
    nacionalidad = models.CharField(max_length=60)
    biografia = models.TextField(blank=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "autores"

    def __str__(self):
        return self.nombre


class Libro(models.Model):
    class Categoria(models.TextChoices):
        INGENIERIA = "ingenieria", "Ingeniería de Software"
        COMPUTACION = "computacion", "Ciencias de la Computación"
        MATEMATICA = "matematica", "Matemática"
        FISICA = "fisica", "Física"
        LITERATURA = "literatura", "Literatura"
        HISTORIA = "historia", "Historia"
        ECONOMIA = "economia", "Economía"
        FILOSOFIA = "filosofia", "Filosofía"

    isbn = models.CharField(
        "ISBN", max_length=13, unique=True,
        validators=[RegexValidator(r"^\d{10}(\d{3})?$", "El ISBN debe tener 10 o 13 dígitos")],
    )
    titulo = models.CharField("título", max_length=200, db_index=True)
    autor = models.ForeignKey(Autor, on_delete=models.PROTECT, related_name="libros")
    editorial = models.CharField(max_length=120)
    anio = models.PositiveSmallIntegerField("año", db_index=True)
    categoria = models.CharField(max_length=15, choices=Categoria.choices, db_index=True)
    stock = models.PositiveIntegerField(default=1)
    piso = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    estante = models.CharField(max_length=10)
    portada_url = models.URLField(blank=True)
    sinopsis = models.TextField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["titulo"]

    def __str__(self):
        return f"{self.titulo} ({self.anio})"

    @property
    def disponible(self):
        return self.stock > 0

    @property
    def ubicacion(self):
        return f"Piso {self.piso} · Estante {self.estante}"


class PrestamoQuerySet(models.QuerySet):
    def marcar_vencidos(self):
        """Actualiza a 'vencido' los préstamos activos cuya fecha ya pasó."""
        hoy = timezone.localdate()
        return self.filter(estado=Prestamo.Estado.ACTIVO, fecha_devolucion__lt=hoy).update(
            estado=Prestamo.Estado.VENCIDO
        )


def fecha_devolucion_por_defecto():
    return timezone.localdate() + timedelta(days=DIAS_PRESTAMO)


class Prestamo(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        DEVUELTO = "devuelto", "Devuelto"
        VENCIDO = "vencido", "Vencido"

    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="prestamos")
    libro = models.ForeignKey(Libro, on_delete=models.PROTECT, related_name="prestamos")
    fecha_prestamo = models.DateField(default=timezone.localdate)
    fecha_devolucion = models.DateField(default=fecha_devolucion_por_defecto)
    fecha_entrega = models.DateField(null=True, blank=True, help_text="Fecha real de devolución")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ACTIVO, db_index=True)
    multa_pagada = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    registrado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True, related_name="prestamos_registrados"
    )

    objects = PrestamoQuerySet.as_manager()

    class Meta:
        ordering = ["-fecha_prestamo", "-id"]

    def __str__(self):
        return f"{self.libro.titulo} → {self.usuario.username} ({self.estado})"

    @property
    def dias_restantes(self):
        """Días hasta la fecha de devolución (negativo si está vencido)."""
        if self.estado == self.Estado.DEVUELTO:
            return 0
        return (self.fecha_devolucion - timezone.localdate()).days

    @property
    def dias_retraso(self):
        referencia = self.fecha_entrega or timezone.localdate()
        return max((referencia - self.fecha_devolucion).days, 0)

    @property
    def multa(self):
        """S/ 2.00 por cada día de retraso."""
        if self.estado == self.Estado.DEVUELTO:
            return self.multa_pagada
        return MULTA_POR_DIA * self.dias_retraso


class Reserva(models.Model):
    """Reservas de libros (docentes / investigadores)."""

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        ATENDIDA = "atendida", "Atendida"
        CANCELADA = "cancelada", "Cancelada"

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="reservas")
    libro = models.ForeignKey(Libro, on_delete=models.CASCADE, related_name="reservas")
    fecha = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)

    class Meta:
        ordering = ["-fecha"]


class SolicitudAdquisicion(models.Model):
    """Solicitudes de compra de nuevos títulos (docentes / investigadores)."""

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="solicitudes")
    titulo = models.CharField(max_length=200)
    autor = models.CharField(max_length=120)
    justificacion = models.TextField()
    fecha = models.DateTimeField(auto_now_add=True)
    aprobada = models.BooleanField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name_plural = "solicitudes de adquisición"
