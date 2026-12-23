"""operacion.exportacion: registro de cada entregable exportado (E5, sesión 3; RT-08, IC-17).

Suma a lo del diccionario (decisión del 5 nov, la exportación se encola): `estado` (encolada, lista o
fallida), `parametros` (municipio, escenario o hallazgos elegidos), `terminado_en`, `error` y `bytes`. Quien
la pidió es `creado_por`. `ruta` y `sha256` se llenan al terminar. Seguridad por fila forzada por campaña
(RT-05, ADR-025): ninguna campaña ve lo que exportó otra.
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado

TIPOS = (
    "resumen_municipal",
    "reporte_semanal",
    "ficha_rival",
    "escenarios",
    "diagnostico",
    "hallazgos",
    "tabla",
)
FORMATOS = ("pdf", "png", "csv", "xlsx")
ESTADOS = ("encolada", "lista", "fallida")


class Exportacion(Auditado):
    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    tipo_entregable = models.TextField()
    formato = models.TextField()
    destinatario = models.TextField()
    parametros = models.JSONField(default=dict, blank=True)
    fuentes = ArrayField(models.TextField(), default=list, blank=True)
    estado = models.TextField(default="encolada")
    ruta = models.TextField(null=True, blank=True)  # noqa: DJ001  vacía hasta que el archivo está listo
    sha256 = models.TextField(null=True, blank=True)  # noqa: DJ001
    bytes = models.BigIntegerField(null=True, blank=True)
    terminado_en = models.DateTimeField(null=True, blank=True)
    error = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin error

    class Meta:
        db_table = 'operacion"."exportacion'
        ordering = ["-creado_en", "-id"]
        verbose_name = "exportación"
        verbose_name_plural = "exportaciones"
        indexes = [models.Index(fields=["campana", "-creado_en"], name="exportacion_campana")]
        constraints = [
            models.CheckConstraint(condition=models.Q(tipo_entregable__in=TIPOS), name="exportacion_tipo"),
            models.CheckConstraint(condition=models.Q(formato__in=FORMATOS), name="exportacion_formato"),
            models.CheckConstraint(condition=models.Q(estado__in=ESTADOS), name="exportacion_estado"),
            models.CheckConstraint(condition=~models.Q(destinatario=""), name="exportacion_destinatario"),
            models.CheckConstraint(
                condition=~models.Q(estado="lista")
                | models.Q(ruta__isnull=False, sha256__isnull=False, bytes__isnull=False),
                name="exportacion_lista_con_archivo",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.tipo_entregable} {self.formato} ({self.estado})"
