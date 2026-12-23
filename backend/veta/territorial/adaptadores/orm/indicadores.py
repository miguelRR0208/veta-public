"""Oro, ámbitos, temas, indicadores y metodologías (IC-14).

El ámbito ordena la información (RF-M1-02); el tema lo subdivide; el indicador dice qué se mide (una fila por
variable publicada) y la metodología, con qué versión metodológica (RT-15). Los valores llegan en el
commit 10 (`oro.indicador_valor`).
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado


class Ambito(Auditado):
    clave = models.TextField(unique=True)
    nombre = models.TextField()
    orden = models.IntegerField()
    es_contexto = models.BooleanField(default=False)

    class Meta:
        db_table = 'oro"."ambito'
        ordering = ["orden"]

    def __str__(self) -> str:
        return self.nombre


class Tema(Auditado):
    ambito = models.ForeignKey(Ambito, on_delete=models.PROTECT, related_name="temas")
    clave = models.TextField()
    nombre = models.TextField()

    class Meta:
        db_table = 'oro"."tema'
        ordering = ["ambito__orden", "clave"]
        constraints = [models.UniqueConstraint(fields=["ambito", "clave"], name="tema_unico_por_ambito")]

    def __str__(self) -> str:
        return self.nombre


def _catalogo(modelo: str, columna: str) -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        f"plataforma.{modelo}", on_delete=models.PROTECT, db_column=columna, related_name="+"
    )


class Indicador(Auditado):
    clave = models.TextField(unique=True)
    clave_catalogo = models.TextField(db_index=True)
    tema = models.ForeignKey(Tema, on_delete=models.PROTECT, related_name="indicadores")
    nombre = models.TextField()
    definicion = models.TextField()
    unidad = _catalogo("DomUnidadIndicador", "unidad")
    formula = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = indicador publicado tal cual
    denominador = models.TextField(null=True, blank=True)  # noqa: DJ001  obligatorio en porcentajes y tasas
    sentido = _catalogo("DomSentidoIndicador", "sentido")
    nivel_minimo = _catalogo("DomNivelTerritorial", "nivel_minimo")
    solo_estatal = models.BooleanField(default=False)
    conjunto = models.ForeignKey(
        "ingesta.Conjunto", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    variables_origen = ArrayField(models.TextField(), null=True, blank=True)
    frecuencia = _catalogo("DomRitmo", "frecuencia")
    es_derivado = models.BooleanField(default=False)
    etiquetas = ArrayField(models.TextField(), null=True, blank=True)

    class Meta:
        db_table = 'oro"."indicador'
        ordering = ["clave"]
        constraints = [
            # R11: todo porcentaje o tasa dice sobre qué universo se calcula.
            models.CheckConstraint(
                condition=~models.Q(unidad__in=["porcentaje", "tasa_100mil"])
                | (models.Q(denominador__isnull=False) & ~models.Q(denominador="")),
                name="indicador_porcentaje_con_denominador",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.clave} {self.nombre}"


class Metodologia(Auditado):
    indicador = models.ForeignKey(Indicador, on_delete=models.PROTECT, related_name="metodologias")
    version = models.TextField()
    vigente_desde = models.DateField()
    ruptura = models.BooleanField(default=False)
    nota = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin nota

    class Meta:
        db_table = 'oro"."metodologia'
        ordering = ["indicador", "vigente_desde"]
        constraints = [
            models.UniqueConstraint(fields=["indicador", "version"], name="metodologia_unica_por_indicador")
        ]

    def __str__(self) -> str:
        return f"{self.indicador_id} {self.version}"
