"""campana.indicador_demanda: qué indicador oficial se cruza con cada tema de la demanda (UI-14; E11).

Por campaña, con seguridad por fila forzada (RT-05). La siembra `catalogos/indicador_demanda_por_omision.csv`
(comando `configurar_demanda`) y se edita en el panel. Tema e indicador se guardan por su clave, como columnas
simples (ADR-035: gira no apunta con llaves foráneas a tablas de `entorno` ni de `territorial`); la aplicación
comprueba que existan al guardar.
"""

from django.db import models

from .base import Auditado


class IndicadorDemanda(Auditado):
    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    tema = models.TextField()  # clave de oro.tema_discurso
    indicador = models.TextField()  # clave de oro.indicador (p. ej. I-050.PCN_VPH_AGUADV)

    class Meta:
        db_table = 'campana"."indicador_demanda'
        ordering = ["campana", "tema", "indicador"]
        verbose_name = "indicador de la demanda"
        verbose_name_plural = "indicadores de la demanda"
        constraints = [
            models.UniqueConstraint(fields=["campana", "tema", "indicador"], name="indicador_demanda_unico"),
        ]

    def __str__(self) -> str:
        return f"{self.tema} ↔ {self.indicador}"
