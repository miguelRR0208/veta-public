"""Plata de la Encuesta Intercensal 2025: una fila por territorio (la entidad y sus municipios).

Guarda todas las variables del archivo (no solo las del catálogo), cada una con sus cinco estimadores como
texto exacto: `{"POBTOT": {"valor": "1681468", "error_estandar": "19281.56", "limite_inferior": ...,
"limite_superior": ..., "cv": ...}}`. Así un indicador nuevo de la EIC no obliga a reprocesar la versión.
"""

from django.db import models

from .plata_mg2025 import FilaConjunto


class TerritorioEic2025(FilaConjunto):
    nivel = models.TextField()  # entidad o municipio
    nombre = models.TextField()
    censo_completo = models.BooleanField(default=False)  # «*» del INEGI: sin error de muestra
    muestra_insuficiente = models.BooleanField(default=False)  # «**» del INEGI
    valores = models.JSONField()

    class Meta:
        db_table = 'plata"."inegi_eic2025_territorio'
        ordering = ["cvegeo"]
        constraints = [models.UniqueConstraint(fields=["carga", "cvegeo"], name="eic2025_territorio_unico")]

    def __str__(self) -> str:
        return f"{self.cvegeo} {self.nombre}"
