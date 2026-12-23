"""lectura.cobertura_municipio: cobertura por municipio, campaña y actor (RF-M3-15; ADR-030; E4 y E11).

Tabla por campaña con seguridad por fila forzada (RT-05): la llena el trabajador, nadie la escribe a mano.
Desde E11 lleva una fila por actor (el candidato y cada rival, con las mismas reglas); `es_candidato` marca la
fila que lee la prioridad. Las visitas salen de `oro.evento` y las menciones y propuestas de las tablas del
discurso: se leen aquí con SQL, en la lectura, porque `gira` no importa a `entorno` (igual que
`lectura.visita`). El municipio es su `cvegeo` de texto, como en el resto de gira.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.db import connection, models, transaction

from veta.gira.dominio.cobertura import (
    CLASIFICACIONES,
    AmbitosDelActor,
    Cobertura,
    HechosActor,
    HechosMunicipio,
    Periodo,
    conteo,
)


class CoberturaMunicipio(models.Model):
    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    actor = models.ForeignKey("plataforma.Actor", on_delete=models.CASCADE, related_name="+")
    es_candidato = models.BooleanField(default=False)
    cvegeo = models.TextField()
    parametros = models.ForeignKey(
        "plataforma.ParametrosCampana", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    visitas = models.IntegerField()
    ultima_visita = models.DateField(null=True, blank=True)
    visitas_solo_medio_propio = models.IntegerField(default=0)
    ultima_visita_historica = models.DateField(null=True, blank=True)
    ultima_visita_es_publicacion = models.BooleanField(null=True, blank=True)
    menciones = models.IntegerField()
    ultima_mencion = models.DateField(null=True, blank=True)
    # {tipo de afirmación: n} y {tema: n}, de mayor a menor (los 9 tipos de E9, sin agrupar).
    menciones_por_tipo = models.JSONField(default=dict)
    temas_mencion = models.JSONField(default=dict)
    documentos_municipio = models.IntegerField(default=0)
    clasificacion = models.TextField()
    documentos_base = models.IntegerField()
    minimo_documentos = models.IntegerField()
    base_suficiente = models.BooleanField()
    periodo_inicio = models.DateField()
    periodo_fin = models.DateField()
    ambitos_propuesta = ArrayField(models.TextField(), default=list, blank=True)
    huella = models.TextField()
    calculado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lectura"."cobertura_municipio'
        ordering = ["campana", "-es_candidato", "actor", "cvegeo"]
        constraints = [
            models.UniqueConstraint(fields=["campana", "actor", "cvegeo"], name="cobertura_municipio_unica"),
            models.CheckConstraint(
                condition=models.Q(clasificacion__in=list(CLASIFICACIONES)), name="cobertura_clasificacion"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.campana_id}:{self.actor_id}:{self.cvegeo} {self.clasificacion}"


def _filas(sql: str, parametros: list[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, parametros)
        return list(cursor.fetchall())


# Una visita es un evento donde el actor encabeza o acompaña (decisión del 5 nov); su medio es el de su
# documento.
_VISITAS = """
WITH v AS (
    SELECT e.id, e.cvegeo, e.fecha, e.fecha_es_publicacion, x.actor_id, COALESCE(m.es_propio, false) AS propio
    FROM oro.evento e
    JOIN LATERAL (
        SELECT e.actor_id UNION SELECT ea.actor_id FROM oro.evento_actor ea WHERE ea.evento_id = e.id
    ) x ON true
    LEFT JOIN oro.documento d ON d.doc_id = e.doc_id
    LEFT JOIN oro.medio m ON m.id = d.medio_id
    WHERE e.vigente AND e.cvegeo IS NOT NULL AND left(e.cvegeo, 2) = %s AND x.actor_id = ANY(%s)
)
SELECT actor_id, cvegeo,
       count(*) FILTER (WHERE fecha BETWEEN %s AND %s),
       max(fecha) FILTER (WHERE fecha BETWEEN %s AND %s),
       count(*) FILTER (WHERE fecha BETWEEN %s AND %s AND propio),
       max(fecha),
       (array_agg(fecha_es_publicacion ORDER BY fecha DESC, fecha_es_publicacion))[1]
FROM v GROUP BY actor_id, cvegeo
"""

_MENCIONES = """
SELECT a.actor_id, am.cvegeo, a.tipo, t.clave, count(DISTINCT a.id), max(d.fecha)
FROM oro.afirmacion a
JOIN oro.afirmacion_municipio am ON am.afirmacion_id = a.id
JOIN oro.documento d ON d.id = a.documento_id
LEFT JOIN oro.tema_discurso t ON t.id = a.tema_id
WHERE a.vigente AND a.actor_id = ANY(%s) AND left(am.cvegeo, 2) = %s AND d.fecha BETWEEN %s AND %s
GROUP BY a.actor_id, am.cvegeo, a.tipo, t.clave
"""

# Documentos de cada actor en el periodo: por municipio (cvegeo) y en el estado (cvegeo nulo en el total).
_DOCUMENTOS = """
WITH base AS (
    SELECT a.actor_id, am.cvegeo, d.id AS doc
    FROM oro.afirmacion a JOIN oro.documento d ON d.id = a.documento_id
    LEFT JOIN oro.afirmacion_municipio am ON am.afirmacion_id = a.id AND left(am.cvegeo, 2) = %s
    WHERE a.vigente AND a.actor_id = ANY(%s) AND d.fecha BETWEEN %s AND %s
    UNION
    SELECT x.actor_id, CASE WHEN left(e.cvegeo, 2) = %s THEN e.cvegeo END, d.id
    FROM oro.evento e
    JOIN LATERAL (
        SELECT e.actor_id UNION SELECT ea.actor_id FROM oro.evento_actor ea WHERE ea.evento_id = e.id
    ) x ON true
    JOIN oro.documento d ON d.doc_id = e.doc_id
    WHERE e.vigente AND e.fecha BETWEEN %s AND %s AND x.actor_id = ANY(%s)
)
SELECT actor_id, cvegeo, count(DISTINCT doc), GROUPING(cvegeo)
FROM base GROUP BY GROUPING SETS ((actor_id, cvegeo), (actor_id))
"""


class RepositorioCoberturaOrm:
    def municipios(self, cve_ent: str) -> list[str]:
        filas = _filas(
            "SELECT cvegeo FROM oro.territorio WHERE nivel = 'municipio' AND left(cvegeo, 2) = %s ORDER BY 1",
            [cve_ent],
        )
        return [f[0] for f in filas]

    def hechos(self, actores: Sequence[int], cve_ent: str, periodo: Periodo) -> dict[int, HechosActor]:
        rango = [periodo.inicio, periodo.fin]
        ids = list(actores)
        datos: dict[tuple[int, str], dict[str, Any]] = {}
        for actor, cvegeo, n, ultima, propias, historica, es_pub in _filas(
            _VISITAS, [cve_ent, ids, *rango, *rango, *rango]
        ):
            datos.setdefault((actor, cvegeo), {}).update(
                visitas=int(n),
                ultima_visita=ultima,
                visitas_solo_medio_propio=int(propias),
                ultima_visita_historica=historica,
                ultima_visita_es_publicacion=es_pub,
            )
        tipos: dict[tuple[int, str], dict[str, int]] = {}
        temas: dict[tuple[int, str], dict[str, int]] = {}
        for actor, cvegeo, tipo, tema, n, ultima in _filas(_MENCIONES, [ids, cve_ent, *rango]):
            d = datos.setdefault((actor, cvegeo), {})
            d["menciones"] = d.get("menciones", 0) + int(n)
            previa: date | None = d.get("ultima_mencion")
            d["ultima_mencion"] = ultima if previa is None or ultima > previa else previa
            t = tipos.setdefault((actor, cvegeo), {})
            t[tipo] = t.get(tipo, 0) + int(n)
            if tema:
                m = temas.setdefault((actor, cvegeo), {})
                m[tema] = m.get(tema, 0) + int(n)
        base: dict[int, int] = {}
        for actor, cvegeo, n, total in _filas(_DOCUMENTOS, [cve_ent, ids, *rango, cve_ent, *rango, ids]):
            if total:
                base[actor] = int(n)
            elif cvegeo is not None and (actor, cvegeo) in datos:
                datos[(actor, cvegeo)]["documentos"] = int(n)
        salida: dict[int, HechosActor] = {}
        for actor in ids:
            por_municipio = {
                cvegeo: HechosMunicipio(
                    **v,
                    menciones_por_tipo=conteo(tipos.get((a, cvegeo), {})),
                    temas=conteo(temas.get((a, cvegeo), {})),
                )
                for (a, cvegeo), v in datos.items()
                if a == actor
            }
            salida[actor] = HechosActor(por_municipio, base.get(actor, 0))
        return salida

    def ambitos_con_propuesta(self, actor: int, cve_ent: str) -> AmbitosDelActor:
        filas = _filas(
            """
            SELECT DISTINCT pm.cvegeo, am.clave
            FROM oro.propuesta p
            JOIN oro.tema_discurso td ON td.id = p.tema_id
            JOIN oro.ambito am ON am.nombre = td.ambito OR am.clave = td.ambito
            LEFT JOIN oro.propuesta_municipio pm ON pm.propuesta_id = p.id
            WHERE p.vigente AND p.actor_id = %s AND (pm.cvegeo IS NULL OR left(pm.cvegeo, 2) = %s)
            """,
            [actor, cve_ent],
        )
        estatales = frozenset(clave for cvegeo, clave in filas if cvegeo is None)
        por_municipio: dict[str, set[str]] = {}
        for cvegeo, clave in filas:
            if cvegeo is not None:
                por_municipio.setdefault(cvegeo, set()).add(clave)
        return AmbitosDelActor(estatales, {k: frozenset(v) for k, v in por_municipio.items()})

    def huella_guardada(self, campana_id: int) -> str | None:
        valores = set(
            CoberturaMunicipio.objects.filter(campana_id=campana_id).values_list("huella", flat=True)
        )
        return valores.pop() if len(valores) == 1 else None

    def reemplazar(self, campana_id: int, parametros_id: int | None, cobertura: Cobertura) -> int:
        huella = cobertura.huella()
        filas = [
            CoberturaMunicipio(
                campana_id=campana_id,
                actor_id=a.actor_id,
                es_candidato=a.es_candidato,
                cvegeo=f.cvegeo,
                parametros_id=parametros_id,
                visitas=f.hechos.visitas,
                ultima_visita=f.hechos.ultima_visita,
                visitas_solo_medio_propio=f.hechos.visitas_solo_medio_propio,
                ultima_visita_historica=f.hechos.ultima_visita_historica,
                ultima_visita_es_publicacion=f.hechos.ultima_visita_es_publicacion,
                menciones=f.hechos.menciones,
                ultima_mencion=f.hechos.ultima_mencion,
                menciones_por_tipo=dict(f.hechos.menciones_por_tipo),
                temas_mencion=dict(f.hechos.temas),
                documentos_municipio=f.hechos.documentos,
                clasificacion=f.clasificacion,
                documentos_base=a.documentos_base,
                minimo_documentos=cobertura.minimo_documentos,
                base_suficiente=a.documentos_base >= cobertura.minimo_documentos,
                periodo_inicio=cobertura.periodo.inicio,
                periodo_fin=cobertura.periodo.fin,
                ambitos_propuesta=list(f.ambitos_propuesta),
                huella=huella,
            )
            for a in cobertura.actores
            for f in a.filas
        ]
        with transaction.atomic():
            CoberturaMunicipio.objects.filter(campana_id=campana_id).delete()
            CoberturaMunicipio.objects.bulk_create(filas, batch_size=500)
        return len(filas)
