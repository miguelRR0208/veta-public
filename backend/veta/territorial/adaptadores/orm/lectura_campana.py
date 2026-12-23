"""Tablas por campaña de E4 (RF-G-04, RF-M1-07, RF-M1-13): seguridad por fila forzada (RT-05, ADR-025).

- `lectura.segmento_territorio`: segmento por sección y por municipio (decisión D; reemplaza al
  `segmento_seccion` del diccionario).
- `lectura.prioridad_municipio`: los cuatro componentes, el índice, lo que falta, la afinidad y la base de
  la cobertura con que se calculó el déficit de atención.
- `campana.escenario_alianza`: escenarios guardados por la campaña (sí se escriben desde la aplicación).
- `lectura.escenario_resultado`: resultado de cada escenario por sección, municipio y estado.

Las de `lectura` las llena el trabajador (sin auditoría: `calculado_en`). Porcentajes de 0 a 1 y votos con
seis decimales; el margen, en puntos. `estimado` e `incompleto` viajan hasta la pantalla (decisión F).
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado
from .electoral import Eleccion

SEGMENTOS = ["base", "disputa", "recuperable", "perdida"]  # D-25
COBERTURAS = ["atendido", "solo_de_paso", "solo_de_palabra", "ignorado"]  # D-26
REPARTOS = ["proporcional", "iguales"]


def _decimal(**kwargs: object) -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=18, decimal_places=6, **kwargs)  # type: ignore[arg-type]


def _campana() -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")


def _parametros() -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        "plataforma.ParametrosCampana", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )


class SegmentoTerritorio(models.Model):
    campana = _campana()
    parametros = _parametros()
    nivel = models.TextField()
    clave = models.TextField()
    municipio = models.TextField(null=True, blank=True)  # noqa: DJ001  cvegeo de la sección
    porcentaje_actual = _decimal()
    mejor_porcentaje_historico = _decimal()
    primer_rival = models.TextField(null=True, blank=True)  # noqa: DJ001
    porcentaje_primer_rival = _decimal()
    margen = _decimal()
    votos_perdidos = _decimal(null=True, blank=True)
    brecha_para_ganar = _decimal(null=True, blank=True)
    abstencion = _decimal(null=True, blank=True)
    participacion = _decimal(null=True, blank=True)
    lista_nominal = models.IntegerField(null=True, blank=True)
    segmento = models.TextField()
    rivales = models.JSONField(default=dict)
    estimado = models.BooleanField(default=False)
    incompleto = models.BooleanField(default=False)
    elecciones_usadas = models.IntegerField()
    calculado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lectura"."segmento_territorio'
        ordering = ["campana", "nivel", "clave"]
        constraints = [
            models.UniqueConstraint(fields=["campana", "nivel", "clave"], name="segmento_territorio_unico"),
            models.CheckConstraint(
                condition=models.Q(nivel__in=["seccion", "municipio"]), name="segmento_territorio_nivel"
            ),
            models.CheckConstraint(
                condition=models.Q(segmento__in=SEGMENTOS), name="segmento_territorio_d25"
            ),
        ]
        indexes = [models.Index(fields=["campana", "nivel", "municipio"], name="segmento_por_municipio")]

    def __str__(self) -> str:
        return f"{self.campana_id} {self.nivel} {self.clave}: {self.segmento}"


class PrioridadMunicipio(models.Model):
    campana = _campana()
    parametros = _parametros()
    cvegeo = models.TextField()
    segmento = models.TextField(null=True, blank=True)  # noqa: DJ001
    oportunidad = _decimal(null=True, blank=True)
    peso_electoral = _decimal(null=True, blank=True)
    necesidad = _decimal(null=True, blank=True)
    necesidad_marcada = models.BooleanField(default=False)
    deficit_atencion = _decimal(null=True, blank=True)
    # E11: quejas publicadas (componente con peso 0 por omisión) y sus documentos.
    quejas = _decimal(null=True, blank=True)
    quejas_documentos = models.IntegerField(default=0)
    clasificacion_cobertura = models.TextField(null=True, blank=True)  # noqa: DJ001
    cobertura_documentos = models.IntegerField(null=True, blank=True)
    cobertura_minimo = models.IntegerField(null=True, blank=True)
    cobertura_base_suficiente = models.BooleanField(null=True, blank=True)
    cobertura_periodo_inicio = models.DateField(null=True, blank=True)
    cobertura_periodo_fin = models.DateField(null=True, blank=True)
    indice = _decimal(null=True, blank=True)
    faltantes = ArrayField(models.TextField(), default=list, blank=True)
    afinidad_tematica = _decimal(null=True, blank=True)
    debilidad = models.BooleanField(null=True, blank=True)
    temas_afinidad = ArrayField(models.TextField(), default=list, blank=True)
    temas_cubiertos = ArrayField(models.TextField(), default=list, blank=True)
    estimado = models.BooleanField(default=False)
    incompleto = models.BooleanField(default=False)
    clave_calculo = models.TextField()
    calculado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lectura"."prioridad_municipio'
        ordering = ["campana", "cvegeo"]
        constraints = [
            models.UniqueConstraint(fields=["campana", "cvegeo"], name="prioridad_municipio_unica"),
            models.CheckConstraint(
                condition=models.Q(clasificacion_cobertura__isnull=True)
                | models.Q(clasificacion_cobertura__in=COBERTURAS),
                name="prioridad_cobertura_d26",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.campana_id} {self.cvegeo}: {self.indice}"


class EscenarioAlianza(Auditado):
    campana = _campana()
    nombre = models.TextField()
    eleccion_base = models.ForeignKey(Eleccion, on_delete=models.PROTECT, related_name="+")
    partidos = ArrayField(models.TextField())  # claves de oro.partido
    transferencias = models.JSONField(default=dict)  # {clave: "0" a "100"}; sin dato = 100
    reparto = models.TextField()
    supuestos = models.TextField()
    parametros = _parametros()  # versión de la configuración del último cálculo
    rivales_usados = models.JSONField(default=list)

    class Meta:
        db_table = 'campana"."escenario_alianza'
        ordering = ["campana", "nombre"]
        verbose_name = "escenario de alianza"
        verbose_name_plural = "escenarios de alianza"
        constraints = [
            models.UniqueConstraint(fields=["campana", "nombre"], name="escenario_nombre_unico"),
            models.CheckConstraint(condition=models.Q(reparto__in=REPARTOS), name="escenario_reparto"),
        ]

    def __str__(self) -> str:
        return self.nombre


class EscenarioResultado(models.Model):
    campana = _campana()
    escenario = models.ForeignKey(EscenarioAlianza, on_delete=models.CASCADE, related_name="resultados")
    nivel = models.TextField()
    clave = models.TextField()
    votos_combinacion = _decimal()
    primer_rival = models.TextField(null=True, blank=True)  # noqa: DJ001
    votos_primer_rival = _decimal()
    gana = models.BooleanField()
    margen_votos = _decimal()
    estimado = models.BooleanField(default=False)
    calculado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lectura"."escenario_resultado'
        ordering = ["escenario", "nivel", "clave"]
        constraints = [
            models.UniqueConstraint(fields=["escenario", "nivel", "clave"], name="escenario_resultado_unico"),
            models.CheckConstraint(
                condition=models.Q(nivel__in=["estado", "municipio", "seccion"]),
                name="escenario_resultado_nivel",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.escenario_id} {self.nivel} {self.clave}"
