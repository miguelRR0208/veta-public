"""Plata común del procesador tabular genérico (E6, sesión 3; decisión del 6 nov: tabla larga común).

Una fila por (carga, fila de origen, variable): el valor numérico exacto o el texto, más las dimensiones que,
con la clave territorial, identifican la fila (año, tipo de delito…). Así agregar un conjunto es configurar su
`esquema_esperado`, sin migraciones. Las marcas de calidad (`plata.marca_calidad`) apuntan a la primera fila
de su fila de origen y llevan la variable en `columna`.
"""

from django.db import models

from .plata_mg2025 import FilaConjunto


class DatoTabular(FilaConjunto):
    variable = models.TextField()
    valor = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)
    texto = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = variable numérica o sin dato
    dimensiones = models.JSONField(default=dict, blank=True)
    # E13, sesión 5: precisión publicada de una estimación de encuesta (vacía en todo lo demás). Pasa a oro
    # con el valor; un CV de 30 % o más se marca `precision_baja` al consolidar.
    error_estandar = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)
    cv = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)
    limite_inferior = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)
    limite_superior = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)

    class Meta:
        db_table = 'plata"."dato_tabular'
        ordering = ["carga", "fila_origen", "variable"]
        indexes = [models.Index(fields=["carga", "cvegeo", "variable"], name="dato_tabular_consulta")]
        constraints = [
            models.UniqueConstraint(fields=["carga", "fila_origen", "variable"], name="dato_tabular_unico"),
        ]

    def __str__(self) -> str:
        return f"{self.cvegeo} {self.variable}"
