"""«Lo que destaca» y datos citables (E5, sesión 2; RF-M1-04, RF-M1-11).

- `lectura.destacado`: por campaña, con seguridad por fila forzada (decisión AF, RT-05). La llena el
  trabajador con los parámetros de la campaña; nadie la escribe a mano (sin auditoría: `calculado_en`).
  Suma a lo del diccionario `valor_id` (con él la pantalla abre de dónde sale la cifra) y `marcas`.
- `oro.dato_citable`: pública (la cifra oficial es un hecho, no interpretación). Una vigente por tema y
  territorio; suma a lo del diccionario `indicador_valor_anterior_id` (la comparación en el tiempo de la
  frase, decisión 4b del 5 nov).

Los repositorios están en `repositorio_destacados.py`.
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from veta.territorial.dominio.destacados import REGLAS

from .base import Auditado
from .indicadores import Indicador, Tema
from .territorio import Territorio
from .valores import IndicadorValor


class Destacado(models.Model):
    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    territorio = models.ForeignKey(Territorio, on_delete=models.CASCADE, related_name="+")
    indicador = models.ForeignKey(Indicador, on_delete=models.CASCADE, related_name="+")
    valor = models.ForeignKey(IndicadorValor, on_delete=models.CASCADE, related_name="+")
    regla = models.TextField()
    explicacion = models.TextField()
    marcas = ArrayField(models.TextField(), null=True, blank=True)
    calculado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lectura"."destacado'
        ordering = ["campana", "territorio", "indicador", "regla"]
        constraints = [
            models.UniqueConstraint(
                fields=["campana", "territorio", "indicador", "regla"], name="destacado_unico"
            ),
            models.CheckConstraint(condition=models.Q(regla__in=list(REGLAS)), name="destacado_regla_valida"),
        ]
        indexes = [models.Index(fields=["campana", "territorio"], name="destacado_territorio")]

    def __str__(self) -> str:
        return f"{self.regla} {self.indicador_id} en {self.territorio_id}"


class DatoCitable(Auditado):
    tema = models.ForeignKey(Tema, on_delete=models.PROTECT, related_name="+")
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT, related_name="+")
    indicador_valor = models.ForeignKey(IndicadorValor, on_delete=models.PROTECT, related_name="+")
    indicador_valor_anterior = models.ForeignKey(
        IndicadorValor, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    frase = models.TextField()
    revisado_por = models.BigIntegerField(null=True, blank=True)
    revisado_en = models.DateTimeField(null=True, blank=True)
    vigente = models.BooleanField(default=True)

    class Meta:
        db_table = 'oro"."dato_citable'
        verbose_name = "dato citable"
        verbose_name_plural = "datos citables"
        ordering = ["-vigente", "territorio", "tema"]
        constraints = [
            models.UniqueConstraint(
                fields=["tema", "territorio"],
                condition=models.Q(vigente=True),
                name="dato_citable_vigente_unico",
            ),
            models.CheckConstraint(
                condition=models.Q(revisado_por__isnull=True, revisado_en__isnull=True)
                | models.Q(revisado_en__isnull=False),
                name="dato_citable_revision_con_fecha",
            ),
        ]

    def __str__(self) -> str:
        return self.frase
