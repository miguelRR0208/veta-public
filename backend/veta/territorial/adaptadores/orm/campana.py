"""Configuración por campaña del mapa, la ficha y el cálculo electoral (RF-G-05, RF-M1-10; UI-02, E4).

Qué ámbitos ve la campaña y en qué orden, y qué indicadores colorean el mapa (uno abre por defecto); sin
filas, se usa el orden del catálogo. Desde E4, también las elecciones de referencia con su peso (ADR-027) y
los indicadores que cuentan como necesidad (ADR-024). Datos privados de la campaña: seguridad por fila forzada
(RT-05, ADR-025).
"""

from django.db import models

from .base import Auditado
from .electoral import Eleccion
from .indicadores import Ambito, Indicador


class AmbitoCampana(Auditado):
    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    ambito = models.ForeignKey(Ambito, on_delete=models.PROTECT, related_name="+")
    orden = models.IntegerField()
    visible = models.BooleanField(default=True)

    class Meta:
        db_table = 'campana"."ambito_campana'
        ordering = ["campana", "orden"]
        constraints = [models.UniqueConstraint(fields=["campana", "ambito"], name="ambito_unico_por_campana")]

    def __str__(self) -> str:
        return f"{self.campana_id}:{self.ambito_id}"


class IndicadorMapa(Auditado):
    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    indicador = models.ForeignKey(Indicador, on_delete=models.PROTECT, related_name="+")
    orden = models.IntegerField()
    por_defecto = models.BooleanField(default=False)

    class Meta:
        db_table = 'campana"."indicador_mapa'
        ordering = ["campana", "orden"]
        constraints = [
            models.UniqueConstraint(fields=["campana", "indicador"], name="indicador_mapa_unico_por_campana"),
            models.UniqueConstraint(
                fields=["campana"], condition=models.Q(por_defecto=True), name="un_indicador_por_defecto"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.campana_id}:{self.indicador_id}"


class EleccionReferencia(Auditado):
    """Elecciones con las que se pondera el porcentaje actual de la campaña; los pesos suman 100 (lo valida
    el caso de uso, porque la regla es del conjunto de filas)."""

    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    eleccion = models.ForeignKey(Eleccion, on_delete=models.PROTECT, related_name="+")
    peso = models.DecimalField(max_digits=6, decimal_places=3)

    class Meta:
        db_table = 'campana"."eleccion_referencia'
        ordering = ["campana", "eleccion"]
        verbose_name = "elección de referencia"
        verbose_name_plural = "elecciones de referencia"
        constraints = [
            models.UniqueConstraint(fields=["campana", "eleccion"], name="eleccion_referencia_unica"),
            models.CheckConstraint(
                condition=models.Q(peso__gt=0, peso__lte=100), name="eleccion_referencia_peso"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.campana_id}:{self.eleccion_id} ({self.peso})"


class IndicadorNecesidad(Auditado):
    """Indicadores que cuentan como necesidad en el índice de prioridad (ADR-024)."""

    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    indicador = models.ForeignKey(Indicador, on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'campana"."indicador_necesidad'
        ordering = ["campana", "indicador"]
        verbose_name = "indicador de necesidad"
        verbose_name_plural = "indicadores de necesidad"
        constraints = [
            models.UniqueConstraint(fields=["campana", "indicador"], name="indicador_necesidad_unico"),
        ]

    def __str__(self) -> str:
        return f"{self.campana_id}:{self.indicador_id}"
