"""Plata de la lista nominal por sección y sexo del DERFE (INE, I-133), recortada a `VETA_ENTIDADES`.

Solo conteos agregados de la lista nominal (R1): las columnas de padrón no se leen. `seccion` vacía es la fila
de residentes en el extranjero (sección 0 en el archivo). `cve_mun_ine` es la clave municipal del INE, que no
es la del INEGI: la sección se liga en oro por su número dentro del marco. `cvegeo` es la entidad.
"""

from django.db import models

from .plata_mg2025 import FilaConjunto


class ListaNominalSeccionIne(FilaConjunto):
    cve_ent = models.TextField()
    seccion = models.IntegerField(null=True, blank=True)  # vacía = residentes en el extranjero
    distrito_federal = models.IntegerField(null=True, blank=True)
    cve_mun_ine = models.IntegerField(null=True, blank=True)
    hombres = models.IntegerField(null=True, blank=True)
    mujeres = models.IntegerField(null=True, blank=True)
    no_binario = models.IntegerField(null=True, blank=True)
    total = models.IntegerField()

    class Meta:
        db_table = 'plata"."ine_lista_nominal_seccion'
        ordering = ["version", "fila_origen"]
        constraints = [
            models.UniqueConstraint(fields=["carga", "fila_origen"], name="ine_lista_nominal_unica")
        ]

    def __str__(self) -> str:
        return f"{self.cve_ent}-{self.seccion}: {self.total}"
