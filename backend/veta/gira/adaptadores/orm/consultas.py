"""Consultas estatales de gira con SQL de solo lectura (implementa `LectorConsultasGira`; E11).

Lo de otros módulos se lee de sus vistas de lectura y de `oro` sin importar su código (decisión 2 del 12 nov):
la prioridad de `territorial`, la demanda de `entorno` y los valores de los indicadores. Lo que es por campaña
(cobertura, prioridad e indicadores de la demanda) corre en el contexto de seguridad de la petición (RT-05).
"""

from collections.abc import Collection
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Any

from django.db import connection

from veta.gira.dominio.cobertura import FilaCobertura, HechosMunicipio, conteo
from veta.gira.dominio.demanda import IndicadorDelTema, SenalLeida
from veta.gira.dominio.problemas import PercepcionLeida, SenalDetalle
from veta.gira.puertos.consultas import BaseActor, PrioridadLeida
from veta.gira.puertos.lectura import ActorEvento, VisitaLeida

from .cobertura import CoberturaMunicipio


def _filas(sql: str, parametros: list[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, parametros)
        return list(cursor.fetchall())


def _fraccion(valor: Decimal | None) -> Fraction | None:
    return None if valor is None else Fraction(valor)


_VISITAS = """
SELECT v.evento_id, v.actor_clave, v.actor_nombre, v.actor_tipo, v.fecha, v.fecha_es_publicacion, v.tipo,
       v.localidad, v.con_quien, v.doc_id, v.documento_titulo, v.documento_url, v.medio, v.medio_propio,
       v.cvegeo, (%s::text IS NOT NULL AND v.actor_clave <> %s::text) AS acompana
FROM lectura.visita v
WHERE (%s::text IS NULL OR v.actor_clave = %s::text OR EXISTS (
        SELECT 1 FROM oro.evento_actor ea JOIN oro.actor c ON c.id = ea.actor_id
        WHERE ea.evento_id = v.evento_pk AND c.clave = %s::text))
  AND (%s::text IS NULL OR v.cvegeo = %s::text)
  AND (%s::date IS NULL OR v.fecha >= %s::date)
  AND (%s::date IS NULL OR v.fecha <= %s::date)
ORDER BY v.fecha DESC, v.evento_id
"""

# Por visita: sus actores y las afirmaciones vigentes de su documento (actor y tema).
_AFIRMACIONES_VISITA = """
SELECT e.evento_id,
       ARRAY(SELECT e.actor_id UNION SELECT ea.actor_id FROM oro.evento_actor ea WHERE ea.evento_id = e.id),
       a.actor_id, t.clave
FROM oro.evento e
LEFT JOIN oro.documento d ON d.doc_id = e.doc_id AND d.vigente
LEFT JOIN oro.afirmacion a ON a.documento_id = d.id AND a.vigente
LEFT JOIN oro.tema_discurso t ON t.id = a.tema_id
WHERE e.evento_id = ANY(%s)
"""

_INDICADORES = """
SELECT di.tema, i.clave, i.nombre, i.sentido, it.periodo_etiqueta, it.cvegeo, it.valor
FROM campana.indicador_demanda di
JOIN oro.indicador i ON i.clave = di.indicador
LEFT JOIN LATERAL (
    SELECT x.periodo_etiqueta, x.metodologia_id
    FROM lectura.indicador_territorio x
    WHERE x.indicador_id = i.id AND x.nivel = 'municipio' AND left(x.cvegeo, 2) = %s
    ORDER BY x.periodo_inicio DESC NULLS LAST, x.periodo_etiqueta DESC
    LIMIT 1
) ult ON true
LEFT JOIN lectura.indicador_territorio it
       ON it.indicador_id = i.id AND it.nivel = 'municipio' AND left(it.cvegeo, 2) = %s
      AND it.periodo_etiqueta = ult.periodo_etiqueta
      AND it.metodologia_id IS NOT DISTINCT FROM ult.metodologia_id
WHERE di.campana_id = %s
ORDER BY di.tema, i.clave, it.cvegeo
"""


class LectorConsultasGiraOrm:
    def visitas_estado(
        self, actor: str | None, cvegeo: str | None, desde: date | None, hasta: date | None
    ) -> list[VisitaLeida]:
        filas = _filas(
            _VISITAS, [actor, actor, actor, actor, actor, cvegeo, cvegeo, desde, desde, hasta, hasta]
        )
        return [
            VisitaLeida(
                evento_id=f[0],
                actor=ActorEvento(f[1], f[2], f[3]),
                fecha=f[4],
                fecha_es_publicacion=f[5],
                tipo=f[6],
                localidad=f[7],
                con_quien=tuple(f[8] or ()),
                doc_id=f[9],
                documento_titulo=f[10],
                documento_url=f[11],
                medio=f[12],
                medio_propio=f[13],
                cvegeo=f[14],
                acompana=f[15],
            )
            for f in filas
        ]

    def afirmaciones_de_visitas(
        self, evento_ids: Collection[str]
    ) -> dict[str, tuple[frozenset[int], list[tuple[int, str | None]]]]:
        salida: dict[str, tuple[frozenset[int], list[tuple[int, str | None]]]] = {}
        if not evento_ids:
            return salida
        for evento_id, actores, actor_id, tema in _filas(_AFIRMACIONES_VISITA, [list(evento_ids)]):
            _, afirmaciones = salida.setdefault(evento_id, (frozenset(actores or ()), []))
            if actor_id is not None:
                afirmaciones.append((actor_id, tema))
        return salida

    def cobertura(self, campana_id: int, actor_id: int) -> tuple[dict[str, FilaCobertura], BaseActor | None]:
        filas = list(CoberturaMunicipio.objects.filter(campana_id=campana_id, actor_id=actor_id))
        if not filas:
            return {}, None
        primera = filas[0]
        base = BaseActor(
            primera.periodo_inicio,
            primera.periodo_fin,
            primera.documentos_base,
            primera.minimo_documentos,
            primera.base_suficiente,
        )
        return {
            f.cvegeo: FilaCobertura(
                actor_id=actor_id,
                cvegeo=f.cvegeo,
                hechos=HechosMunicipio(
                    visitas=f.visitas,
                    ultima_visita=f.ultima_visita,
                    visitas_solo_medio_propio=f.visitas_solo_medio_propio,
                    menciones=f.menciones,
                    ultima_mencion=f.ultima_mencion,
                    menciones_por_tipo=conteo(f.menciones_por_tipo),
                    temas=conteo(f.temas_mencion),
                    documentos=f.documentos_municipio,
                    ultima_visita_historica=f.ultima_visita_historica,
                    ultima_visita_es_publicacion=f.ultima_visita_es_publicacion,
                ),
                clasificacion=f.clasificacion,
                ambitos_propuesta=tuple(f.ambitos_propuesta),
            )
            for f in filas
        }, base

    def prioridad(self, campana_id: int) -> dict[str, PrioridadLeida]:
        filas = _filas(
            "SELECT cvegeo, indice, deficit_atencion FROM lectura.prioridad_municipio WHERE campana_id = %s",
            [campana_id],
        )
        return {c: PrioridadLeida(_fraccion(i), _fraccion(d)) for c, i, d in filas}

    def nombres_municipios(self) -> dict[str, str]:
        return dict(_filas("SELECT cvegeo, nombre FROM oro.territorio WHERE nivel = 'municipio'", []))  # type: ignore[arg-type]

    def senales_demanda(self, desde: date | None) -> list[SenalLeida]:
        filas = _filas(
            """
            SELECT cvegeo, tema_clave, tipo, documento_id, fecha, medio_propio
            FROM lectura.demanda_municipio WHERE %s::date IS NULL OR fecha >= %s::date
            """,
            [desde, desde],
        )
        return [SenalLeida(c, t, tipo, d, f, bool(p)) for c, t, tipo, d, f, p in filas]

    def senales_detalle(self) -> list[SenalDetalle]:
        filas = _filas(
            """
            SELECT id, cvegeo, tema_clave, asunto, tipo, formulada_por, documento_id, fecha, documento_tipo,
                   documento_titulo, medio_clave, medio_nombre, cita, cita_verificada
            FROM lectura.demanda_senal ORDER BY fecha, id
            """,
            [],
        )
        return [SenalDetalle(*[*f[:13], bool(f[13])]) for f in filas]

    def percepciones(self) -> list[PercepcionLeida]:
        filas = _filas(
            """
            SELECT id, cvegeo, sobre, sobre_nombre, sobre_tipo, tono, quien, tema_clave, asunto, documento_id,
                   fecha, documento_tipo, documento_titulo, medio_clave, medio_nombre, cita, cita_verificada
            FROM lectura.percepcion ORDER BY fecha, id
            """,
            [],
        )
        return [PercepcionLeida(*[*f[:16], bool(f[16])]) for f in filas]

    def nombres_temas(self) -> dict[str, str]:
        return dict(_filas("SELECT clave, descripcion FROM oro.tema_discurso", []))  # type: ignore[arg-type]

    def indicadores_demanda(self, campana_id: int, cve_ent: str) -> list[IndicadorDelTema]:
        agrupados: dict[tuple[str, str], dict[str, Any]] = {}
        for tema, clave, nombre, sentido, periodo, cvegeo, valor in _filas(
            _INDICADORES, [cve_ent, cve_ent, campana_id]
        ):
            d = agrupados.setdefault(
                (tema, clave), {"nombre": nombre, "sentido": sentido, "periodo": periodo, "valores": {}}
            )
            if cvegeo is not None:
                d["valores"][cvegeo] = _fraccion(valor)
        return [
            IndicadorDelTema(tema, clave, d["nombre"], d["sentido"], d["periodo"], d["valores"])
            for (tema, clave), d in agrupados.items()
        ]
