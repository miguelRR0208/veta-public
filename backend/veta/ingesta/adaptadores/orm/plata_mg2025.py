"""Plata del Marco Geoestadístico 2025 (I-005): entidades y municipios recortados a `VETA_ENTIDADES`.

Geometría en EPSG:6372 (proyección del INEGI, en metros), como MultiPolygon. Cada fila lleva su versión y
su carga (linaje, RT-02); las marcas de calidad viven en `plata.marca_calidad`.
"""

from django.contrib.gis.db import models as gis
from django.db import models

from .base import Auditado
from .bronce import Version
from .plata import Carga


class FilaConjunto(Auditado):
    """Columnas comunes de las tablas de plata por conjunto (diccionario de datos)."""

    version = models.ForeignKey(Version, on_delete=models.PROTECT, related_name="+")
    carga = models.ForeignKey(Carga, on_delete=models.PROTECT, related_name="+")
    cvegeo = models.TextField()
    fila_origen = models.IntegerField()

    class Meta:
        abstract = True


class EntidadMg2025(FilaConjunto):
    cve_ent = models.TextField()
    nomgeo = models.TextField()
    geom = gis.MultiPolygonField(srid=6372)

    class Meta:
        db_table = 'plata"."inegi_mg2025_entidad'
        ordering = ["cvegeo"]
        constraints = [models.UniqueConstraint(fields=["carga", "cvegeo"], name="mg2025_entidad_unica")]

    def __str__(self) -> str:
        return f"{self.cvegeo} {self.nomgeo}"


class MunicipioMg2025(FilaConjunto):
    cve_ent = models.TextField()
    cve_mun = models.TextField()
    nomgeo = models.TextField()
    geom = gis.MultiPolygonField(srid=6372)

    class Meta:
        db_table = 'plata"."inegi_mg2025_municipio'
        ordering = ["cvegeo"]
        constraints = [models.UniqueConstraint(fields=["carga", "cvegeo"], name="mg2025_municipio_unico")]

    def __str__(self) -> str:
        return f"{self.cvegeo} {self.nomgeo}"
