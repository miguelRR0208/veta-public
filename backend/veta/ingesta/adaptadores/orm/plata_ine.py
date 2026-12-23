"""Plata del marco geográfico electoral del INE (`mgs_32`, I-135): secciones recortadas a `VETA_ENTIDADES`.

Geometría reproyectada a EPSG:6372 (el INE publica en UTM 13 norte). `cvegeo` es la clave del municipio
(entidad más municipio a tres dígitos) para ligar la sección al catálogo territorial. `tipo_ine` guarda el
código tal cual (2, 3, 4): su significado está por confirmar y no pasa a oro.
"""

from django.contrib.gis.db import models as gis
from django.db import models

from .plata_mg2025 import FilaConjunto


class SeccionIne(FilaConjunto):
    cve_ent = models.TextField()
    cve_mun = models.TextField()
    seccion = models.IntegerField()
    distrito_federal = models.IntegerField()
    distrito_local = models.IntegerField()
    tipo_ine = models.TextField()
    geom = gis.MultiPolygonField(srid=6372)

    class Meta:
        db_table = 'plata"."ine_seccion'
        ordering = ["cve_ent", "seccion"]
        constraints = [
            models.UniqueConstraint(fields=["carga", "cve_ent", "seccion"], name="ine_seccion_unica")
        ]

    def __str__(self) -> str:
        return f"{self.cve_ent}-{self.seccion}"
