"""Oro, catálogo territorial (IC-15, ADR-016): el supertipo `oro.territorio` y sus subtipos.

Toda cifra territorial apunta a `oro.territorio`, sin importar el nivel. Entidad y municipio comparten su
llave con su fila de territorio. Geometría en EPSG:6372 (metros); al mapa se sirve en 4326 (commit 11).
Las localidades llegan con el ITER (commit 8).
"""

from django.contrib.gis.db import models as gis
from django.db import models

from .base import Auditado

# Valores permitidos de las unidades y los cruces espaciales (E7, Sesión 3).
# Van a nivel de módulo y no solo en el cuerpo de la clase: el cuerpo de una clase anidada
# (`Meta`) NO ve los nombres del cuerpo de la clase exterior, así que `TIPOS`/`METODOS`
# desnudos dentro de `Meta` daban `NameError` al importar el módulo y ningún comando de
# Django arrancaba. Las clases siguen exponiéndolos como `TIPOS` y `METODOS`.
TIPOS_UNIDAD_ESPACIAL = ("acuifero", "nucleo_agrario", "cobertura_movil", "otro")
METODOS_CRUCE_ESPACIAL = ("interseccion_area", "punto_en_poligono")


class Territorio(Auditado):
    nivel = models.ForeignKey(
        "plataforma.DomNivelTerritorial", on_delete=models.PROTECT, db_column="nivel", related_name="+"
    )
    cvegeo = models.TextField(unique=True)
    nombre = models.TextField()
    nombre_normalizado = models.TextField(db_index=True)
    padre = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="hijos")

    class Meta:
        db_table = 'oro"."territorio'
        ordering = ["cvegeo"]

    def __str__(self) -> str:
        return f"{self.cvegeo} {self.nombre}"


class Entidad(Auditado):
    territorio = models.OneToOneField(Territorio, on_delete=models.PROTECT, primary_key=True)
    cve_ent = models.TextField(unique=True)
    geom = gis.MultiPolygonField(srid=6372, null=True, blank=True)  # la pone el Marco Geoestadístico
    version = models.ForeignKey(
        "ingesta.Version", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = 'oro"."entidad'
        ordering = ["cve_ent"]

    def __str__(self) -> str:
        return self.cve_ent


class Municipio(Auditado):
    territorio = models.OneToOneField(Territorio, on_delete=models.PROTECT, primary_key=True)
    entidad = models.ForeignKey(
        Entidad, on_delete=models.PROTECT, to_field="cve_ent", db_column="cve_ent", related_name="municipios"
    )
    cve_mun = models.TextField()
    cabecera = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin dato (diccionario)
    area_km2 = models.DecimalField(max_digits=14, decimal_places=4)
    geom = gis.MultiPolygonField(srid=6372)
    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."municipio'
        ordering = ["entidad", "cve_mun"]
        constraints = [
            models.UniqueConstraint(fields=["entidad", "cve_mun"], name="municipio_unico_por_entidad"),
            models.CheckConstraint(condition=models.Q(area_km2__gt=0), name="municipio_area_positiva"),
        ]

    def __str__(self) -> str:
        return f"{self.entidad_id}{self.cve_mun}"


class Localidad(Auditado):
    """Localidad INEGI (ITER 2020): punto en EPSG:6372 y población del Censo 2020.

    El ámbito (urbana o rural) queda vacío hasta poder leer la capa de localidades del Marco (ver plan).
    """

    territorio = models.OneToOneField(Territorio, on_delete=models.PROTECT, primary_key=True)
    municipio = models.ForeignKey(Municipio, on_delete=models.PROTECT, related_name="localidades")
    ambito = models.ForeignKey(
        "plataforma.DomAmbitoLocalidad",
        on_delete=models.PROTECT,
        db_column="ambito",
        related_name="+",
        null=True,
        blank=True,
    )
    punto = gis.PointField(srid=6372, null=True, blank=True)
    poblacion_2020 = models.IntegerField(null=True, blank=True)
    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."localidad'
        ordering = ["territorio"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(poblacion_2020__gte=0) | models.Q(poblacion_2020__isnull=True),
                name="localidad_poblacion_no_negativa",
            ),
        ]

    def __str__(self) -> str:
        return str(self.territorio_id)


class EquivalenciaClave(Auditado):
    """Traducción de claves externas (Banxico, IMSS, RAN, nombre) a la clave del INEGI, con vigencia."""

    sistema = models.TextField()
    clave_externa = models.TextField()
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT, related_name="equivalencias")
    vigente_desde = models.DateField()
    vigente_hasta = models.DateField(null=True, blank=True)
    metodo = models.TextField()

    class Meta:
        db_table = 'oro"."equivalencia_clave'
        constraints = [
            models.UniqueConstraint(
                fields=["sistema", "clave_externa", "vigente_desde"], name="equivalencia_unica_por_vigencia"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.sistema}:{self.clave_externa}"


class UnidadEspacial(Auditado):
    """Unidad espacial que no es municipio (E7, Sesión 3, RT-14, IC-15): acuífero, núcleo
    agrario o polígono de cobertura móvil. Se carga completa, sin recortar por municipio; su
    versión es la de la fuente que la trajo."""

    TIPOS = TIPOS_UNIDAD_ESPACIAL

    tipo = models.TextField()
    clave_origen = models.TextField()
    atributos = models.JSONField(null=True, blank=True)  # ej.: operador y tecnología de cobertura
    geom = gis.MultiPolygonField(srid=6372)
    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."unidad_espacial'
        ordering = ["tipo", "clave_origen"]
        constraints = [
            models.UniqueConstraint(
                fields=["tipo", "clave_origen", "version"], name="unidad_espacial_unica_por_version"
            ),
            models.CheckConstraint(
                condition=models.Q(tipo__in=TIPOS_UNIDAD_ESPACIAL), name="unidad_espacial_tipo_valido"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.tipo}:{self.clave_origen}"


class CruceEspacial(Auditado):
    """Cruce precalculado de una unidad espacial con un municipio o una localidad (E7, Sesión 3,
    RT-14, IC-15, ADR-015). `proporcion_area` es la parte del área de la unidad que cae en ese
    territorio (6 decimales); en punto en polígono no hay área que repartir y queda nula. Se
    recalcula cuando cambia la versión de cualquiera de los dos."""

    METODOS = METODOS_CRUCE_ESPACIAL

    unidad_espacial = models.ForeignKey(
        UnidadEspacial, on_delete=models.CASCADE, related_name="cruces"
    )  # derivado de la unidad: al retirarla, sus cruces se van con ella (RT-16)
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT, related_name="+")
    proporcion_area = models.DecimalField(max_digits=7, decimal_places=6, null=True, blank=True)
    metodo = models.TextField()

    class Meta:
        db_table = 'oro"."cruce_espacial'
        ordering = ["unidad_espacial", "territorio"]
        constraints = [
            models.UniqueConstraint(fields=["unidad_espacial", "territorio"], name="cruce_espacial_unico"),
            models.CheckConstraint(
                condition=models.Q(metodo__in=METODOS_CRUCE_ESPACIAL), name="cruce_espacial_metodo_valido"
            ),
            models.CheckConstraint(
                condition=models.Q(proporcion_area__gte=0, proporcion_area__lte=1)
                | models.Q(proporcion_area__isnull=True),
                name="cruce_espacial_proporcion_entre_cero_y_uno",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.unidad_espacial} -> {self.territorio_id}"
