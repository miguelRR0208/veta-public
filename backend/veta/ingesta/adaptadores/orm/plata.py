"""Zona plata, tablas comunes (diccionario de datos): cada corrida (carga), el resultado de cada regla
(validación), lo detenido para corregirse (cuarentena) y las marcas que acompañan a un valor que pasó.

Las tablas tipadas de cada conjunto (`plata.inegi_eic2025_municipio`…) llegan con su procesador.
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado
from .bronce import Version


class Carga(Auditado):
    version = models.ForeignKey(Version, on_delete=models.PROTECT, related_name="cargas")
    regla_version = models.TextField()
    inicio = models.DateTimeField(auto_now_add=True)
    fin = models.DateTimeField(null=True, blank=True)
    estado = models.ForeignKey(
        "plataforma.DomEstadoCarga", on_delete=models.PROTECT, db_column="estado", related_name="+"
    )
    filas_leidas = models.IntegerField(null=True, blank=True)
    filas_cargadas = models.IntegerField(null=True, blank=True)
    filas_detenidas = models.IntegerField(null=True, blank=True)
    # E6, reprocesar una versión: versión del procesador, carga vigente y columnas leídas (cambio de formato).
    procesador_version = models.TextField(default="1")
    vigente = models.BooleanField(default=False)
    columnas = ArrayField(models.TextField(), null=True, blank=True)

    class Meta:
        db_table = 'plata"."carga'
        ordering = ["-inicio"]
        constraints = [
            # Idempotencia (ADR-015): la misma versión con las mismas reglas y el mismo procesador, una vez.
            models.UniqueConstraint(
                fields=["version", "regla_version", "procesador_version"],
                name="carga_unica_por_version_reglas_y_procesador",
            ),
            # Las consultas leen una sola carga por versión.
            models.UniqueConstraint(
                fields=["version"], condition=models.Q(vigente=True), name="carga_vigente_unica_por_version"
            ),
        ]

    def __str__(self) -> str:
        return f"carga {self.pk} de la versión {self.version_id} ({self.estado_id})"


class Validacion(Auditado):
    carga = models.ForeignKey(Carga, on_delete=models.PROTECT, related_name="validaciones")
    regla = models.ForeignKey(
        "plataforma.DomReglaValidacion", on_delete=models.PROTECT, db_column="regla", related_name="+"
    )
    accion = models.ForeignKey(
        "plataforma.DomAccionValidacion", on_delete=models.PROTECT, db_column="accion", related_name="+"
    )
    alcance = models.ForeignKey(
        "plataforma.DomAlcanceValidacion", on_delete=models.PROTECT, db_column="alcance", related_name="+"
    )
    fila_origen = models.IntegerField(null=True, blank=True)
    columna = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = alcance archivo (diccionario)
    valor_leido = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin valor (diccionario)
    detalle = models.TextField()
    umbral = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin umbral (diccionario)

    class Meta:
        db_table = 'plata"."validacion'
        ordering = ["carga", "fila_origen"]

    def __str__(self) -> str:
        return f"{self.regla_id} ({self.accion_id}, {self.alcance_id})"


class Cuarentena(Auditado):
    validacion = models.ForeignKey(Validacion, on_delete=models.PROTECT, related_name="cuarentenas")
    registro_original = models.JSONField()
    estado = models.ForeignKey(
        "plataforma.DomEstadoCuarentena",
        on_delete=models.PROTECT,
        db_column="estado",
        related_name="+",
        default="pendiente",
    )
    correccion = models.JSONField(null=True, blank=True)
    motivo = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin resolver (diccionario)
    resuelto_por = models.BigIntegerField(null=True, blank=True)
    resuelto_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'plata"."cuarentena'
        ordering = ["-creado_en"]

    def __str__(self) -> str:
        return f"cuarentena {self.pk} ({self.estado_id})"


class MarcaCalidad(Auditado):
    carga = models.ForeignKey(Carga, on_delete=models.PROTECT, related_name="marcas")
    tabla = models.TextField()
    fila_id = models.BigIntegerField()
    # Variable marcada cuando la fila de plata guarda muchas (la EIC: una fila por territorio).
    columna = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = toda la fila
    tipo = models.ForeignKey(
        "plataforma.DomTipoMarca", on_delete=models.PROTECT, db_column="tipo", related_name="+"
    )
    detalle = models.TextField()

    class Meta:
        db_table = 'plata"."marca_calidad'
        ordering = ["tabla", "fila_id"]
        indexes = [models.Index(fields=["tabla", "fila_id"], name="marca_por_fila")]

    def __str__(self) -> str:
        return f"{self.tipo_id} en {self.tabla}:{self.fila_id}"
