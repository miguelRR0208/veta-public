"""Oro, registro canónico de cada cifra (IC-14): `oro.indicador_valor`.

Un valor por indicador, territorio, periodo y metodología, con su precisión (error estándar, CV, límites del
intervalo), su origen, sus marcas de calidad (que viajan hasta la pantalla, RF-M1-09) y la versión de bronce
de la que salió (RT-02). Las comparaciones contra el estado y el periodo anterior no se guardan aquí: se
calculan en `lectura` (commit 11).
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado
from .indicadores import Indicador, Metodologia
from .territorio import Territorio

# Cifras oficiales exactas (convención del modelo: numeric). 20 dígitos con 6 decimales cubren los
# conteos estatales, los porcentajes y las tasas de las fuentes de la fase 1.


class IndicadorValor(Auditado):
    indicador = models.ForeignKey(Indicador, on_delete=models.PROTECT, related_name="valores")
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT, related_name="valores")
    periodo_inicio = models.DateField()
    periodo_fin = models.DateField()
    periodo_etiqueta = models.TextField()
    metodologia = models.ForeignKey(Metodologia, on_delete=models.PROTECT, related_name="valores")
    valor = models.DecimalField(
        max_digits=20, decimal_places=6, null=True, blank=True
    )  # vacío si la fuente no lo publica; nunca se inventa
    error_estandar = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    cv = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    limite_inferior = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    limite_superior = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    origen = models.ForeignKey(
        "plataforma.DomOrigenValor", on_delete=models.PROTECT, db_column="origen", related_name="+"
    )
    confiabilidad = models.ForeignKey(
        "plataforma.DomConfianza",
        on_delete=models.PROTECT,
        db_column="confiabilidad",
        related_name="+",
        null=True,
        blank=True,
    )
    marcas = ArrayField(models.TextField(), null=True, blank=True)
    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."indicador_valor'
        ordering = ["indicador", "territorio", "periodo_inicio"]
        constraints = [
            models.UniqueConstraint(
                fields=["indicador", "territorio", "periodo_etiqueta", "metodologia"],
                name="indicador_valor_unico",
            ),
            models.CheckConstraint(
                condition=models.Q(periodo_fin__gte=models.F("periodo_inicio")),
                name="indicador_valor_periodo",
            ),
            models.CheckConstraint(
                condition=models.Q(limite_inferior__isnull=True)
                | models.Q(limite_superior__isnull=True)
                | models.Q(limite_inferior__lte=models.F("limite_superior")),
                name="indicador_valor_limites",
            ),
        ]
        indexes = [models.Index(fields=["territorio", "indicador"], name="valor_por_territorio")]

    def __str__(self) -> str:
        return f"{self.indicador_id}@{self.territorio_id} {self.periodo_etiqueta}"


class IndicadorReferencia(Auditado):
    """La cifra nacional de un indicador (E13, sesión 5; decisión 4 de la sesión 0): referencia para leer
    la del estado en «Mi estado» (la marca gris). No es un territorio: no entra al catálogo territorial, al
    mapa ni a los cruces. Misma precisión, marcas y linaje que `oro.indicador_valor`; llega con la clave
    «00» en plata."""

    indicador = models.ForeignKey(Indicador, on_delete=models.PROTECT, related_name="referencias")
    periodo_inicio = models.DateField()
    periodo_fin = models.DateField()
    periodo_etiqueta = models.TextField()
    metodologia = models.ForeignKey(Metodologia, on_delete=models.PROTECT, related_name="referencias")
    valor = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    error_estandar = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    cv = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    limite_inferior = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    limite_superior = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    marcas = ArrayField(models.TextField(), null=True, blank=True)
    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."indicador_referencia'
        ordering = ["indicador", "periodo_inicio"]
        constraints = [
            models.UniqueConstraint(
                fields=["indicador", "periodo_etiqueta", "metodologia"], name="indicador_referencia_unica"
            ),
            models.CheckConstraint(
                condition=models.Q(periodo_fin__gte=models.F("periodo_inicio")),
                name="indicador_referencia_periodo",
            ),
            models.CheckConstraint(
                condition=models.Q(limite_inferior__isnull=True)
                | models.Q(limite_superior__isnull=True)
                | models.Q(limite_inferior__lte=models.F("limite_superior")),
                name="indicador_referencia_limites",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.indicador_id}@nacional {self.periodo_etiqueta}"
