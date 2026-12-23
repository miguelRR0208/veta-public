"""Oro, electoral (ADR-017, ADR-018, ADR-027): marcos geográficos electorales, sus secciones y su
correspondencia; elecciones, partidos, opciones de boleta, casillas y votos por casilla.

Cada sección pertenece a un marco; los resultados se guardan siempre en el marco con que se votó. Un marco
sin cartografía (2021, por número de sección) deja `geom` vacío. Geometría en EPSG:6372.

Los votos se guardan como los publica la autoridad, por columna del acta (formato largo): el reparto de las
combinaciones (ADR-017) se hace al leer, nunca se guarda repartido.
"""

from django.contrib.gis.db import models as gis
from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado
from .territorio import Entidad, Municipio


class MarcoElectoral(Auditado):
    entidad = models.ForeignKey(
        Entidad, on_delete=models.PROTECT, to_field="cve_ent", db_column="cve_ent", related_name="+"
    )
    acuerdo = models.TextField()
    procesos = models.TextField()
    vigente_desde = models.DateField()
    vigente_hasta = models.DateField(null=True, blank=True)
    distritos_federales = models.IntegerField(null=True, blank=True)
    distritos_locales = models.IntegerField(null=True, blank=True)
    secciones = models.IntegerField(null=True, blank=True)
    version = models.ForeignKey(
        "ingesta.Version", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = 'oro"."marco_electoral'
        ordering = ["entidad", "vigente_desde"]
        constraints = [models.UniqueConstraint(fields=["entidad", "acuerdo"], name="marco_unico_por_acuerdo")]

    def __str__(self) -> str:
        return f"{self.entidad_id} {self.acuerdo}"


class Seccion(Auditado):
    marco = models.ForeignKey(MarcoElectoral, on_delete=models.PROTECT, related_name="secciones_marco")
    entidad = models.ForeignKey(
        Entidad, on_delete=models.PROTECT, to_field="cve_ent", db_column="cve_ent", related_name="+"
    )
    seccion = models.IntegerField()
    distrito_federal = models.IntegerField(null=True, blank=True)
    distrito_local = models.IntegerField(null=True, blank=True)
    municipio = models.ForeignKey(Municipio, on_delete=models.PROTECT, related_name="secciones")
    tipo = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin confirmar (diccionario)
    geom = gis.MultiPolygonField(srid=6372, null=True, blank=True)

    class Meta:
        db_table = 'oro"."seccion'
        ordering = ["marco", "entidad", "seccion"]
        constraints = [
            models.UniqueConstraint(fields=["marco", "entidad", "seccion"], name="seccion_unica_por_marco"),
            models.CheckConstraint(condition=models.Q(seccion__gt=0), name="seccion_numero_positivo"),
            models.CheckConstraint(
                condition=models.Q(tipo__isnull=True) | models.Q(tipo__in=["urbana", "rural", "mixta"]),
                name="seccion_tipo_valido",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.entidad_id}-{self.seccion}"


class SeccionCorrespondencia(Auditado):
    origen = models.ForeignKey(Seccion, on_delete=models.CASCADE, related_name="correspondencias")
    destino = models.ForeignKey(Seccion, on_delete=models.PROTECT, related_name="+")
    proporcion = models.DecimalField(max_digits=7, decimal_places=6)
    base = models.TextField()
    metodo = models.TextField()

    class Meta:
        db_table = 'oro"."seccion_correspondencia'
        constraints = [
            models.UniqueConstraint(fields=["origen", "destino"], name="correspondencia_unica"),
            models.CheckConstraint(
                condition=models.Q(proporcion__gt=0, proporcion__lte=1), name="correspondencia_proporcion"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    base__in=["poblacion_censo_2020", "area", "lista_nominal", "numero_seccion"]
                ),
                name="correspondencia_base_valida",
            ),
        ]


class Eleccion(Auditado):
    entidad = models.ForeignKey(
        Entidad, on_delete=models.PROTECT, to_field="cve_ent", db_column="cve_ent", related_name="+"
    )
    cargo = models.ForeignKey(
        "plataforma.DomCargo", on_delete=models.PROTECT, db_column="cargo", related_name="+"
    )
    anio = models.IntegerField()
    fecha_jornada = models.DateField()
    proceso = models.TextField()
    marco = models.ForeignKey(MarcoElectoral, on_delete=models.PROTECT, related_name="elecciones")
    tipo_computo = models.TextField(default="computo")
    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."eleccion'
        ordering = ["entidad", "anio", "cargo"]
        constraints = [
            models.UniqueConstraint(fields=["entidad", "cargo", "anio"], name="eleccion_unica"),
            models.CheckConstraint(
                condition=models.Q(tipo_computo__in=["computo", "prep"]), name="eleccion_tipo_computo"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.cargo_id} {self.anio} ({self.entidad_id})"


class Partido(Auditado):
    """Se siembra por sigla desde las boletas; el nombre y el ámbito se corrigen en el panel."""

    clave = models.TextField(unique=True)
    nombre = models.TextField()
    ambito = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = por confirmar en el panel
    # Liga el partido con el catálogo de actores: desde él se sabe qué partidos son de la campaña y cuáles
    # forman cada coalición (E4, decisión B). Se edita en el panel; nulo = sin ligar.
    actor = models.ForeignKey(
        "plataforma.Actor", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    vigente_desde = models.DateField(null=True, blank=True)
    vigente_hasta = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'oro"."partido'
        ordering = ["clave"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ambito__isnull=True) | models.Q(ambito__in=["nacional", "local"]),
                name="partido_ambito_valido",
            )
        ]

    def __str__(self) -> str:
        return self.nombre


class OpcionBoleta(Auditado):
    eleccion = models.ForeignKey(Eleccion, on_delete=models.CASCADE, related_name="opciones")
    clave_columna = models.TextField()
    tipo = models.ForeignKey(
        "plataforma.DomTipoOpcionBoleta", on_delete=models.PROTECT, db_column="tipo", related_name="+"
    )
    partidos: "models.ManyToManyField[Partido, OpcionBoletaPartido]" = models.ManyToManyField(
        Partido, through="OpcionBoletaPartido", related_name="opciones"
    )

    class Meta:
        db_table = 'oro"."opcion_boleta'
        ordering = ["eleccion", "id"]
        constraints = [
            models.UniqueConstraint(fields=["eleccion", "clave_columna"], name="opcion_unica_por_eleccion")
        ]

    def __str__(self) -> str:
        return self.clave_columna


class OpcionBoletaPartido(models.Model):
    opcion_boleta = models.ForeignKey(OpcionBoleta, on_delete=models.CASCADE, related_name="+")
    partido = models.ForeignKey(Partido, on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."opcion_boleta_partido'
        constraints = [
            models.UniqueConstraint(fields=["opcion_boleta", "partido"], name="opcion_partido_unico")
        ]

    def __str__(self) -> str:
        return f"{self.opcion_boleta_id}-{self.partido_id}"


class Casilla(Auditado):
    eleccion = models.ForeignKey(Eleccion, on_delete=models.PROTECT, related_name="casillas")
    seccion = models.ForeignKey(Seccion, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    municipio = models.ForeignKey(
        Municipio, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    distrito_local = models.IntegerField(null=True, blank=True)
    tipo = models.ForeignKey(
        "plataforma.DomTipoCasilla", on_delete=models.PROTECT, db_column="tipo", related_name="+"
    )
    numero = models.IntegerField(null=True, blank=True)
    contigua = models.IntegerField(null=True, blank=True)
    principio = models.TextField(default="mr")
    anulada = models.BooleanField(default=False)
    lista_nominal = models.IntegerField(null=True, blank=True)
    total_votos = models.IntegerField(null=True, blank=True)  # nulo solo en las anuladas
    instalada = models.BooleanField(null=True, blank=True)
    estatus_acta = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = no lo publica (2024)
    fila_origen = models.IntegerField()  # fila de plata (hoja × 100 000 + fila de Excel), para rastrear
    marcas = ArrayField(models.TextField(), null=True, blank=True)

    class Meta:
        db_table = 'oro"."casilla'
        ordering = ["eleccion", "fila_origen"]
        constraints = [
            # La básica y la especial de 2024 no traen número: el nulo cuenta como valor (decisión del
            # 4 nov, sesión 3). Municipio y distrito distinguen el voto anticipado, que no tiene sección.
            # No aplica a las casillas que la fuente numeró igual que otra con votos distintos (marca
            # `identificador_repetido`, Fresnillo 2021): son casillas distintas.
            models.UniqueConstraint(
                fields=[
                    "eleccion",
                    "municipio",
                    "distrito_local",
                    "seccion",
                    "tipo",
                    "numero",
                    "contigua",
                    "principio",
                ],
                name="casilla_unica",
                nulls_distinct=False,
                condition=models.Q(marcas__isnull=True)
                | ~models.Q(marcas__contains=["identificador_repetido"]),
            ),
            models.CheckConstraint(condition=models.Q(principio__in=["mr", "rp"]), name="casilla_principio"),
            models.CheckConstraint(
                condition=models.Q(anulada=True) | models.Q(total_votos__isnull=False),
                name="casilla_total_salvo_anulada",
            ),
            models.CheckConstraint(
                condition=models.Q(total_votos__isnull=True) | models.Q(total_votos__gte=0),
                name="casilla_total_no_negativo",
            ),
            models.CheckConstraint(
                condition=models.Q(lista_nominal__isnull=True) | models.Q(lista_nominal__gte=0),
                name="casilla_lista_no_negativa",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.eleccion_id} {self.seccion_id} {self.tipo_id} {self.numero or ''}"


class ResultadoCasilla(models.Model):
    """Votos de una opción en una casilla. Celda vacía del acta = la opción no compitió: no hay fila."""

    casilla = models.ForeignKey(Casilla, on_delete=models.CASCADE, related_name="resultados")
    opcion_boleta = models.ForeignKey(OpcionBoleta, on_delete=models.CASCADE, related_name="+")
    votos = models.IntegerField()
    marcas = ArrayField(models.TextField(), null=True, blank=True)

    class Meta:
        db_table = 'oro"."resultado_casilla'
        constraints = [
            models.UniqueConstraint(fields=["casilla", "opcion_boleta"], name="resultado_unico"),
            models.CheckConstraint(condition=models.Q(votos__gte=0), name="resultado_votos_no_negativos"),
        ]

    def __str__(self) -> str:
        return f"{self.casilla_id} {self.opcion_boleta_id}: {self.votos}"


class ListaNominalSeccion(Auditado):
    """Lista nominal por sección del DERFE (INE), por fecha de corte. Solo conteos agregados (R1)."""

    seccion = models.ForeignKey(Seccion, on_delete=models.PROTECT, related_name="listas_nominales")
    fecha_corte = models.DateField()
    total = models.IntegerField()
    hombres = models.IntegerField(null=True, blank=True)
    mujeres = models.IntegerField(null=True, blank=True)
    no_binario = models.IntegerField(null=True, blank=True)
    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."lista_nominal_seccion'
        ordering = ["seccion", "fecha_corte"]
        constraints = [
            models.UniqueConstraint(fields=["seccion", "fecha_corte"], name="lista_nominal_unica"),
            models.CheckConstraint(condition=models.Q(total__gte=0), name="lista_nominal_no_negativa"),
        ]

    def __str__(self) -> str:
        return f"{self.seccion_id} {self.fecha_corte}: {self.total}"


class Candidatura(Auditado):
    """Quién encabezó cada opción en una demarcación (E3, commit 9). Solo quien encabeza (R4).

    En lugar de ligar una coalición (aún sin tabla), guarda los partidos que la postularon (siglas de la
    boleta) o, si es independiente, su columna del acta. `actor` liga con el catálogo cuando es un actor
    público (fuerza por actor, RF-M1-14). `fuente` es el archivo del que se importó o «panel».
    """

    eleccion = models.ForeignKey(Eleccion, on_delete=models.PROTECT, related_name="candidaturas")
    demarcacion_nivel = models.TextField()
    demarcacion_clave = models.TextField()
    partidos = ArrayField(models.TextField(), default=list, blank=True)
    opcion_columna = models.TextField(null=True, blank=True)  # noqa: DJ001  solo independientes
    nombre_candidatura = models.TextField()
    actor = models.ForeignKey(
        "plataforma.Actor", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    fuente = models.TextField(default="panel")

    class Meta:
        db_table = 'oro"."candidatura'
        ordering = ["eleccion", "demarcacion_nivel", "demarcacion_clave", "nombre_candidatura"]
        verbose_name = "candidatura"
        verbose_name_plural = "candidaturas"
        constraints = [
            models.UniqueConstraint(
                fields=["eleccion", "demarcacion_nivel", "demarcacion_clave", "nombre_candidatura"],
                name="candidatura_unica",
            ),
            models.CheckConstraint(
                condition=models.Q(demarcacion_nivel__in=["estado", "municipio", "distrito_local"]),
                name="candidatura_nivel",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.nombre_candidatura} ({self.demarcacion_nivel} {self.demarcacion_clave})"
