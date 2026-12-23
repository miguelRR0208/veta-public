"""Plata del ITER 2020 (I-004): localidades de las entidades de `VETA_ENTIDADES`.

Solo localidades (sin los totales de entidad y municipio ni los agregados 9998 y 9999). Coordenadas en grados
decimales tal como se convirtieron, y el punto en EPSG:6372. La población reservada queda vacía con su marca.
"""

from django.contrib.gis.db import models as gis
from django.db import models

from .plata_mg2025 import FilaConjunto


class LocalidadIter2020(FilaConjunto):
    cve_ent = models.TextField()
    cve_mun = models.TextField()
    cve_loc = models.TextField()
    nom_loc = models.TextField()
    longitud = models.DecimalField(max_digits=16, decimal_places=12, null=True, blank=True)
    latitud = models.DecimalField(max_digits=16, decimal_places=12, null=True, blank=True)
    pobtot = models.IntegerField(null=True, blank=True)
    punto = gis.PointField(srid=6372, null=True, blank=True)

    class Meta:
        db_table = 'plata"."inegi_iter2020_localidad'
        ordering = ["cvegeo"]
        constraints = [models.UniqueConstraint(fields=["carga", "cvegeo"], name="iter2020_localidad_unica")]

    def __str__(self) -> str:
        return f"{self.cvegeo} {self.nom_loc}"
