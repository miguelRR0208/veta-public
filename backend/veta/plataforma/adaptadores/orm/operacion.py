"""Esquema operacion: bitácora, outbox, tareas, avisos y usos de IA (diccionario de datos).

- bitacora: solo inserción para veta_app (RT-07); campana_id nulo = registro del sistema; seguridad por
  fila (la campaña del contexto y los registros del sistema). Sin columnas de auditoría: es inmutable.
- outbox: eventos de ADR-015; sin campana_id (la campaña viaja en la carga, si aplica). Reintentos con
  espera creciente en proximo_intento.
- aviso: IC-18; campana_id nulo = aviso del sistema; seguridad por fila como la bitácora.
- tarea: programación y última ejecución por tarea (E6 la usa); uso_ia: RT-12, vacía en la fase 1.
"""

from django.db import models

from .base import Auditado
from .catalogos import DomAccionBitacora, DomDecisionIA, DomEstadoAviso, DomResultadoTarea, DomTipoAviso


class BitacoraOrm(models.Model):
    momento = models.DateTimeField(auto_now_add=True)
    usuario_id = models.BigIntegerField(null=True, blank=True)
    accion = models.ForeignKey(DomAccionBitacora, on_delete=models.PROTECT, db_column="accion")
    objeto_tipo = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin objeto (diccionario)
    objeto_id = models.BigIntegerField(null=True, blank=True)
    campana_id = models.BigIntegerField(null=True, blank=True)
    detalle = models.JSONField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = 'operacion"."bitacora'
        verbose_name = "registro de bitácora"
        verbose_name_plural = "bitácora"
        indexes = [
            models.Index(fields=["campana_id", "momento"], name="bitacora_campana_momento"),
            models.Index(fields=["momento"], name="bitacora_momento"),
        ]

    def __str__(self) -> str:
        objeto = f" {self.objeto_tipo}:{self.objeto_id}" if self.objeto_tipo else ""
        return f"{self.accion_id}{objeto}"


class OutboxOrm(models.Model):
    evento = models.TextField()
    carga = models.JSONField()
    clave_idempotencia = models.TextField()
    creado_en = models.DateTimeField(auto_now_add=True)
    entregado_en = models.DateTimeField(null=True, blank=True)
    intentos = models.IntegerField(default=0)
    # Agregada el 2 nov 2026 (no estaba en el diccionario): cuándo vence la espera del siguiente reintento.
    proximo_intento = models.DateTimeField(null=True, blank=True)
    error = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin error (diccionario)

    class Meta:
        db_table = 'operacion"."outbox'
        verbose_name = "evento del outbox"
        verbose_name_plural = "outbox"
        constraints = [
            models.UniqueConstraint(
                fields=["evento", "clave_idempotencia"], name="outbox_evento_clave_unica"
            ),
        ]
        indexes = [
            models.Index(
                fields=["id"], name="outbox_pendientes", condition=models.Q(entregado_en__isnull=True)
            ),
        ]

    def __str__(self) -> str:
        return f"{self.evento} [{self.clave_idempotencia}]"


class TareaProgramada(Auditado):
    nombre = models.TextField(unique=True)
    programacion = models.TextField()
    ultima_ejecucion = models.DateTimeField(null=True, blank=True)
    proxima_ejecucion = models.DateTimeField(null=True, blank=True)
    resultado = models.ForeignKey(
        DomResultadoTarea, on_delete=models.PROTECT, db_column="resultado", null=True, blank=True
    )
    # E6: reintentos con espera creciente y cola de errores (ADR-006, ADR-015).
    activa = models.BooleanField(default=True)
    intentos = models.IntegerField(default=0)
    proximo_intento = models.DateTimeField(null=True, blank=True)
    error = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin error (diccionario)
    referencia_tipo = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin referencia
    referencia_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        db_table = 'operacion"."tarea'
        constraints = [
            models.CheckConstraint(condition=models.Q(intentos__gte=0), name="tarea_intentos_no_negativos")
        ]
        verbose_name = "tarea programada"
        verbose_name_plural = "tareas programadas"


class AvisoOrm(Auditado):
    tipo = models.ForeignKey(DomTipoAviso, on_delete=models.PROTECT, db_column="tipo")
    campana_id = models.BigIntegerField(null=True, blank=True)
    mensaje = models.TextField()
    referencia_tipo = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin referencia
    referencia_id = models.BigIntegerField(null=True, blank=True)
    estado = models.ForeignKey(DomEstadoAviso, on_delete=models.PROTECT, db_column="estado", default="nuevo")

    class Meta:
        db_table = 'operacion"."aviso'
        verbose_name = "aviso"
        verbose_name_plural = "avisos"


class RegistroUsoIA(Auditado):
    proceso = models.TextField()
    modelo = models.TextField()
    entrada_ref = models.TextField()
    salida_ref = models.TextField()
    revisado_por = models.BigIntegerField(null=True, blank=True)
    decision = models.ForeignKey(
        DomDecisionIA, on_delete=models.PROTECT, db_column="decision", null=True, blank=True
    )

    class Meta:
        db_table = 'operacion"."uso_ia'
        verbose_name = "uso de IA"
        verbose_name_plural = "usos de IA"


class Respaldo(Auditado):
    """Respaldo cifrado y su prueba de restauración (E6, RT-09, ADR-032). El archivo vive en el volumen
    `respaldos`; al rotarse se borra del disco y el registro queda con `eliminado_en`."""

    momento = models.DateTimeField()
    tipo = models.TextField()  # base, bronce o privado (cierre de E8)
    clase = models.TextField()  # diario, semanal o manual
    ruta = models.TextField()  # relativa al volumen respaldos
    sha256 = models.TextField()
    bytes = models.BigIntegerField()
    # Conteos por tabla (`esquema.tabla`) en la misma instantánea del volcado; en bronce, archivos y bytes.
    conteos = models.JSONField(default=dict)
    restauracion_probada_en = models.DateTimeField(null=True, blank=True)
    restauracion_correcta = models.BooleanField(null=True, blank=True)
    restauracion_detalle = models.JSONField(null=True, blank=True)
    eliminado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'operacion"."respaldo'
        ordering = ["-momento", "-id"]
        verbose_name = "respaldo"
        verbose_name_plural = "respaldos"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(tipo__in=["base", "bronce", "privado"]), name="respaldo_tipo"
            ),
            models.CheckConstraint(
                condition=models.Q(clase__in=["diario", "semanal", "manual"]), name="respaldo_clase"
            ),
            models.CheckConstraint(
                condition=models.Q(sha256__regex=r"^[0-9a-f]{64}$"), name="respaldo_sha256"
            ),
            models.CheckConstraint(condition=models.Q(bytes__gt=0), name="respaldo_bytes_positivos"),
        ]

    def __str__(self) -> str:
        return f"respaldo {self.tipo} {self.clase} del {self.momento:%Y-%m-%d %H:%M}"
