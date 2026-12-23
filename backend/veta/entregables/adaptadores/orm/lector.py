"""Lector de entregables (puerto LectorEntregables): SQL de solo lectura sobre lo que imprimen las vistas.

Lee tablas de otros módulos (lectura, oro, bronce y la campaña) como hace `gira` con el discurso: entregables
no importa sus adaptadores. Lo de la campaña corre en su contexto de seguridad (RT-05). La evidencia del
discurso se abre con el visor de `hallazgos` (capa de aplicación), que sabe llegar al documento.

Las consultas van completas (sin armar SQL con f-strings) y con los valores como parámetros.
"""

import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from django.db import connection

from veta.entorno.aplicacion import evidencia as discurso_entorno
from veta.entregables.dominio.entregable import Cita, Fuente
from veta.entregables.puertos.entregables import (
    ActorDiscurso,
    CifraBasica,
    CitableLeido,
    CitaDiscurso,
    CitaLeida,
    DemandaMunicipioLeida,
    DemandaTemaLeida,
    DestacadoLeido,
    DiscursoLeido,
    ElectoralLeido,
    EscenarioLeido,
    EvidenciaLeida,
    FuerzaLeida,
    HallazgoLeido,
    MunicipioLeido,
    PrioridadLeida,
    ResultadoLeido,
    VisitaInformativa,
    VisitasLeidas,
)
from veta.gira.aplicacion import consultas as consultas_gira
from veta.hallazgos.aplicacion import evidencia as visor
from veta.plataforma.aplicacion import catalogo_actores, configuracion

# La población del resumen es la que muestra la ficha (FichaMunicipio.tsx, decisión del 3 nov).
INDICADOR_POBLACION = "I-001.POBTOT"

MUNICIPIO_SQL = """
SELECT t.cvegeo, t.nombre, m.cabecera, m.area_km2, m.version_id,
       (SELECT count(*) FROM oro.localidad l WHERE l.municipio_id = t.id)
FROM oro.territorio t
JOIN oro.municipio m ON m.territorio_id = t.id
WHERE t.cvegeo = %s AND t.nivel = 'municipio'
"""

POBLACION_SQL = """
SELECT i.nombre, it.valor, i.unidad, it.periodo_etiqueta, it.version_id
FROM lectura.indicador_territorio it
JOIN oro.indicador i ON i.id = it.indicador_id
WHERE i.clave = %s AND it.cvegeo = %s
ORDER BY it.periodo_inicio DESC, it.metodologia_id DESC
LIMIT 1
"""

DESTACADOS_SQL = """
SELECT i.clave, i.nombre, d.regla, d.explicacion, coalesce(d.marcas, '{}'), v.version_id,
       EXISTS (SELECT 1 FROM campana.indicador_necesidad n
               WHERE n.campana_id = d.campana_id AND n.indicador_id = d.indicador_id)
FROM lectura.destacado d
JOIN oro.territorio t ON t.id = d.territorio_id
JOIN oro.indicador i ON i.id = d.indicador_id
JOIN oro.indicador_valor v ON v.id = d.valor_id
WHERE d.campana_id = %s AND t.cvegeo = %s
"""

CITABLES_SQL = """
SELECT tm.nombre, dc.frase, v.version_id, va.version_id,
       coalesce(f.siglas, f.institucion) || ' · ' || c.nombre, v.periodo_etiqueta
FROM oro.dato_citable dc
JOIN oro.territorio t ON t.id = dc.territorio_id
JOIN oro.tema tm ON tm.id = dc.tema_id
JOIN oro.indicador_valor v ON v.id = dc.indicador_valor_id
JOIN bronce.version ve ON ve.id = v.version_id
JOIN bronce.conjunto c ON c.id = ve.conjunto_id
JOIN bronce.fuente f ON f.id = c.fuente_id
LEFT JOIN oro.indicador_valor va ON va.id = dc.indicador_valor_anterior_id
WHERE t.cvegeo = %s AND dc.vigente AND dc.revisado_en IS NOT NULL
ORDER BY tm.nombre
"""

# E11, sesión 3: temas con algún dato citable revisado en la entidad (estatal o de cualquier municipio).
TEMAS_CITABLES_SQL = """
SELECT DISTINCT tm.nombre
FROM oro.dato_citable dc
JOIN oro.territorio t ON t.id = dc.territorio_id
JOIN oro.tema tm ON tm.id = dc.tema_id
WHERE dc.vigente AND dc.revisado_en IS NOT NULL AND left(t.cvegeo, 2) = %s
ORDER BY 1
"""

# 8 dic 2026: un hallazgo con marca de atención (información nueva o evidencia retirada) no se exporta hasta
# que una persona lo vuelva a revisar; para el entregable cuenta como caducado.
HALLAZGOS_POR_ID_SQL = """
SELECT h.id, h.hallazgo_id, h.estado, (h.caducado_en IS NOT NULL OR h.atencion IS NOT NULL),
       h.confianza, h.fecha, h.oracion, h.tipo,
       th.nombre, th.orden, h.caducidad, coalesce(h.marcas, '{}')
FROM campana.hallazgo h
JOIN oro.dom_tipo_hallazgo th ON th.clave = h.tipo
WHERE h.campana_id = %s AND h.hallazgo_id = ANY(%s)
"""

HALLAZGOS_EXPORTABLES_SQL = """
SELECT h.id, h.hallazgo_id, h.estado, (h.caducado_en IS NOT NULL OR h.atencion IS NOT NULL),
       h.confianza, h.fecha, h.oracion, h.tipo,
       th.nombre, th.orden, h.caducidad, coalesce(h.marcas, '{}')
FROM campana.hallazgo h
JOIN oro.dom_tipo_hallazgo th ON th.clave = h.tipo
WHERE h.campana_id = %s AND h.estado = 'revisado' AND h.caducado_en IS NULL AND h.atencion IS NULL
"""

HALLAZGOS_DEL_MUNICIPIO_SQL = """
SELECT h.id, h.hallazgo_id, h.estado, (h.caducado_en IS NOT NULL OR h.atencion IS NOT NULL),
       h.confianza, h.fecha, h.oracion, h.tipo,
       th.nombre, th.orden, h.caducidad, coalesce(h.marcas, '{}')
FROM campana.hallazgo h
JOIN oro.dom_tipo_hallazgo th ON th.clave = h.tipo
WHERE h.campana_id = %s AND h.estado = 'revisado' AND h.caducado_en IS NULL AND h.atencion IS NULL
  AND EXISTS (SELECT 1 FROM campana.hallazgo_municipio hm WHERE hm.hallazgo_id = h.id AND hm.cvegeo = %s)
"""

HALLAZGOS_DEL_ACTOR_SQL = """
SELECT h.id, h.hallazgo_id, h.estado, (h.caducado_en IS NOT NULL OR h.atencion IS NOT NULL),
       h.confianza, h.fecha, h.oracion, h.tipo,
       th.nombre, th.orden, h.caducidad, coalesce(h.marcas, '{}')
FROM campana.hallazgo h
JOIN oro.dom_tipo_hallazgo th ON th.clave = h.tipo
WHERE h.campana_id = %s AND h.estado = 'revisado' AND h.caducado_en IS NULL AND h.atencion IS NULL
  AND EXISTS (SELECT 1 FROM campana.hallazgo_actor ha JOIN oro.actor a ON a.id = ha.actor_id
              WHERE ha.hallazgo_id = h.id AND a.clave = %s)
"""

# E9: el nivel de la candidatura es el de `importar_candidaturas`; el de la lectura dice «distrito».
FUERZA_SQL = """
SELECT dc.nombre, e.anio, e.version_id, c.demarcacion_nivel, c.demarcacion_clave, c.nombre_candidatura,
       c.partidos, c.opcion_columna, r.porcentajes, r.primero, coalesce(r.estimado, false), t.nombre
FROM oro.candidatura c
JOIN oro.actor a ON a.id = c.actor_id
JOIN oro.eleccion e ON e.id = c.eleccion_id
JOIN oro.dom_cargo dc ON dc.clave = e.cargo
LEFT JOIN lectura.resultado_territorio r
       ON r.eleccion_id = c.eleccion_id AND r.clave = c.demarcacion_clave
      AND r.nivel = CASE c.demarcacion_nivel
                    WHEN 'distrito_local' THEN 'distrito' ELSE c.demarcacion_nivel END
LEFT JOIN oro.territorio t
       ON t.cvegeo = c.demarcacion_clave AND c.demarcacion_nivel IN ('municipio', 'estado')
WHERE a.clave = %s
ORDER BY e.anio, dc.nombre, c.demarcacion_clave
"""

EVIDENCIA_SQL = """
SELECT hallazgo_id, tipo_evidencia, clave, referencia_id
FROM campana.hallazgo_evidencia
WHERE hallazgo_id = ANY(%s)
ORDER BY id
"""

DATO_SQL = """
SELECT coalesce(f.siglas, f.institucion), c.nombre, v.periodo_etiqueta, v.version_id
FROM oro.indicador_valor v
JOIN bronce.version ve ON ve.id = v.version_id
JOIN bronce.conjunto c ON c.id = ve.conjunto_id
JOIN bronce.fuente f ON f.id = c.fuente_id
WHERE v.id = %s
"""

ELECTORAL_SQL = """
WITH ref AS (
    SELECT e.id, e.anio, e.version_id, dc.nombre AS cargo
    FROM campana.eleccion_referencia er
    JOIN oro.eleccion e ON e.id = er.eleccion_id
    JOIN oro.dom_cargo dc ON dc.clave = e.cargo
    WHERE er.campana_id = %s
    ORDER BY e.fecha_jornada DESC
    LIMIT 1
)
SELECT ref.cargo, ref.anio, ref.version_id, upper(r.primero), (r.porcentajes ->> r.primero),
       coalesce(r.estimado, false), s.segmento, s.porcentaje_actual, coalesce(s.estimado, false),
       coalesce(s.incompleto, false)
FROM ref
LEFT JOIN lectura.resultado_territorio r ON r.eleccion_id = ref.id AND r.nivel = 'municipio' AND r.clave = %s
LEFT JOIN lectura.segmento_territorio s ON s.campana_id = %s AND s.nivel = 'municipio' AND s.clave = %s
"""

PRIORIDADES_SQL = """
SELECT p.cvegeo, coalesce(t.nombre, p.cvegeo), p.segmento, p.indice, p.oportunidad, p.peso_electoral,
       p.necesidad, p.deficit_atencion, p.clasificacion_cobertura, p.estimado, p.incompleto, p.quejas
FROM lectura.prioridad_municipio p
LEFT JOIN oro.territorio t ON t.cvegeo = p.cvegeo
WHERE p.campana_id = %s
ORDER BY 2
"""

# Elecciones de referencia, el periodo más reciente de cada indicador de necesidad y la lista nominal más
# reciente: los datos con que E4 calcula segmentos y prioridad.
VERSIONES_DIAGNOSTICO_SQL = """
SELECT e.version_id
FROM campana.eleccion_referencia er JOIN oro.eleccion e ON e.id = er.eleccion_id
WHERE er.campana_id = %s
UNION
SELECT ult.version_id FROM (
    SELECT DISTINCT ON (it.indicador_id) it.version_id
    FROM campana.indicador_necesidad n
    JOIN lectura.indicador_territorio it ON it.indicador_id = n.indicador_id AND it.nivel = 'municipio'
    WHERE n.campana_id = %s
    ORDER BY it.indicador_id, it.periodo_inicio DESC
) ult
UNION
SELECT max(version_id) FROM oro.lista_nominal_seccion
"""

ESCENARIO_SQL = """
SELECT ea.id, ea.nombre, dc.nombre || ' ' || e.anio, e.version_id, ea.partidos, ea.transferencias, ea.reparto,
       ea.supuestos
FROM campana.escenario_alianza ea
JOIN oro.eleccion e ON e.id = ea.eleccion_base_id
JOIN oro.dom_cargo dc ON dc.clave = e.cargo
WHERE ea.campana_id = %s AND ea.id = %s
"""

RESULTADOS_ESCENARIO_SQL = """
SELECT r.nivel, r.clave, coalesce(t.nombre, r.clave), r.gana, r.margen_votos, r.estimado
FROM lectura.escenario_resultado r
LEFT JOIN oro.territorio t ON t.cvegeo = r.clave
WHERE r.campana_id = %s AND r.escenario_id = %s AND r.nivel IN ('estado', 'municipio')
"""

FUENTES_SQL = """
SELECT coalesce(f.siglas, f.institucion), c.nombre, v.fecha_corte, v.fecha_publicacion
FROM bronce.version v
JOIN bronce.conjunto c ON c.id = v.conjunto_id
JOIN bronce.fuente f ON f.id = c.fuente_id
WHERE v.id = ANY(%s)
"""


def _filas(sql: str, parametros: Sequence[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as c:
        c.execute(sql, list(parametros))
        return list(c.fetchall())


def _json(valor: Any) -> dict[str, str]:
    """El jsonb llega como texto en SQL crudo (Django no lo decodifica fuera del ORM)."""
    datos = json.loads(valor) if isinstance(valor, str) else (valor or {})
    return {str(k): str(v) for k, v in datos.items()}


def _decimal(valor: Any) -> Decimal | None:
    return None if valor is None else Decimal(str(valor))


class LectorEntregablesOrm:
    def campana(self, campana_id: int) -> str | None:
        filas = _filas("SELECT nombre FROM campana.campana WHERE id = %s", [campana_id])
        return filas[0][0] if filas else None

    def municipio(self, cvegeo: str) -> MunicipioLeido | None:
        filas = _filas(MUNICIPIO_SQL, [cvegeo])
        if not filas:
            return None
        clave, nombre, cabecera, area, version, localidades = filas[0]
        poblacion = _filas(POBLACION_SQL, [INDICADOR_POBLACION, cvegeo])
        return MunicipioLeido(
            cvegeo=clave,
            nombre=nombre,
            cabecera=cabecera,
            area_km2=_decimal(area),
            localidades=localidades or None,  # sin ITER cargado no se afirma «0 localidades»
            poblacion=None
            if not poblacion
            else CifraBasica(poblacion[0][0], _decimal(poblacion[0][1]), *poblacion[0][2:5]),
            version_id=version,
        )

    def destacados(self, campana_id: int, cvegeo: str) -> list[DestacadoLeido]:
        return [
            DestacadoLeido(clave, nombre, regla, explicacion, tuple(marcas), version, necesidad)
            for clave, nombre, regla, explicacion, marcas, version, necesidad in _filas(
                DESTACADOS_SQL, [campana_id, cvegeo]
            )
        ]

    def citables(self, cvegeo: str) -> list[CitableLeido]:
        return [
            CitableLeido(tema, frase, tuple(v for v in (version, anterior) if v is not None), fuente, periodo)
            for tema, frase, version, anterior, fuente, periodo in _filas(CITABLES_SQL, [cvegeo])
        ]

    def hallazgos(
        self, campana_id: int, *, cvegeo: str | None = None, ids: tuple[str, ...] | None = None
    ) -> list[HallazgoLeido]:
        if ids is not None:
            filas = _filas(HALLAZGOS_POR_ID_SQL, [campana_id, list(ids)])
        elif cvegeo is not None:
            filas = _filas(HALLAZGOS_DEL_MUNICIPIO_SQL, [campana_id, cvegeo])
        else:
            filas = _filas(HALLAZGOS_EXPORTABLES_SQL, [campana_id])
        return self._hallazgos(filas)

    @staticmethod
    def _hallazgos(filas: list[tuple[Any, ...]]) -> list[HallazgoLeido]:
        evidencia: dict[int, list[EvidenciaLeida]] = defaultdict(list)
        for hallazgo, tipo, clave, referencia in _filas(EVIDENCIA_SQL, [[f[0] for f in filas]]):
            evidencia[hallazgo].append(EvidenciaLeida(tipo, clave, referencia))
        return [
            HallazgoLeido(
                hallazgo_id=f[1],
                estado=f[2],
                caducado=f[3],
                confianza=f[4],
                fecha=f[5],
                oracion=f[6],
                tipo=f[7],
                tipo_nombre=f[8],
                tipo_orden=f[9],
                caducidad=f[10],
                marcas=tuple(f[11]),
                evidencia=tuple(evidencia[f[0]]),
            )
            for f in filas
        ]

    def hallazgos_de_actor(self, campana_id: int, actor: str) -> list[HallazgoLeido]:
        return self._hallazgos(_filas(HALLAZGOS_DEL_ACTOR_SQL, [campana_id, actor]))

    def fuerza_electoral(self, actor: str) -> list[FuerzaLeida]:
        salida = []
        for (
            cargo, anio, version, nivel, clave, nombre, partidos, columna, porcentajes, primero, estimado,
            territorio,
        ) in _filas(FUERZA_SQL, [actor]):  # fmt: skip
            columnas = [*(partidos or []), *([columna] if columna else [])]
            datos = porcentajes if isinstance(porcentajes, dict) else json.loads(porcentajes or "{}")
            presentes = [Decimal(str(datos[c])) for c in columnas if c in datos]
            demarcacion = territorio or (f"Distrito local {clave}" if nivel == "distrito_local" else clave)
            salida.append(
                FuerzaLeida(
                    eleccion=f"{cargo} {anio}",
                    demarcacion=demarcacion,
                    nombre_candidatura=nombre,
                    partidos=tuple(columnas),
                    porcentaje=sum(presentes, Decimal(0)) if presentes else None,
                    primero=primero is not None and primero in columnas,
                    estimado=bool(estimado),
                    version_id=version,
                )
            )
        return salida

    def cita(self, evidencia: EvidenciaLeida) -> CitaLeida | None:
        if evidencia.tipo == "indicador_valor":
            filas = _filas(DATO_SQL, [evidencia.referencia_id])
            if not filas:
                return None
            institucion, conjunto, periodo, version = filas[0]
            return CitaLeida(
                Cita(f"{institucion} · {conjunto}", None, False, f"periodo {periodo}"), version_id=version
            )
        try:
            e = visor.abrir_evidencia(evidencia.tipo, evidencia.clave)
        except (*visor.NoEncontrado, *visor.ClaveNoValida):
            return None
        documento = e.documento
        if documento is None:
            return CitaLeida(
                Cita(f"{evidencia.tipo.replace('_', ' ').capitalize()} {e.clave}", e.fecha, False, None)
            )
        # Una nota se fecha por su publicación (R11); un evento, por el día del evento si se sabe.
        es_publicacion = dict(e.datos).get("fecha_es_publicacion", "si") == "si"
        fecha = documento.fecha if es_publicacion else e.fecha
        return CitaLeida(Cita(documento.medio, fecha, es_publicacion, e.localizador), medio=documento.medio)

    def electoral(self, campana_id: int, cvegeo: str) -> ElectoralLeido | None:
        filas = _filas(ELECTORAL_SQL, [campana_id, cvegeo, campana_id, cvegeo])
        if not filas:
            return None
        cargo, anio, version, ganador, porcentaje, estimado_r, segmento, actual, estimado_s, incompleto = (
            filas[0]
        )
        return ElectoralLeido(
            eleccion=f"{cargo} {anio}",
            version_id=version,
            ganador=ganador,
            porcentaje_ganador=_decimal(porcentaje),
            estimado=bool(estimado_r or estimado_s),
            segmento=segmento,
            porcentaje_campana=_decimal(actual),
            incompleto=bool(incompleto),
        )

    def prioridades(self, campana_id: int) -> list[PrioridadLeida]:
        return [
            PrioridadLeida(
                cvegeo=f[0],
                nombre=f[1],
                segmento=f[2],
                indice=_decimal(f[3]),
                componentes={
                    "oportunidad": _decimal(f[4]),
                    "peso_electoral": _decimal(f[5]),
                    "necesidad": _decimal(f[6]),
                    "deficit_atencion": _decimal(f[7]),
                    "quejas": _decimal(f[11]),
                },
                cobertura=f[8],
                estimado=f[9],
                incompleto=f[10],
            )
            for f in _filas(PRIORIDADES_SQL, [campana_id])
        ]

    def versiones_diagnostico(self, campana_id: int) -> list[int]:
        return sorted(
            v for (v,) in _filas(VERSIONES_DIAGNOSTICO_SQL, [campana_id, campana_id]) if v is not None
        )

    def escenario(self, campana_id: int, escenario_id: int) -> EscenarioLeido | None:
        filas = _filas(ESCENARIO_SQL, [campana_id, escenario_id])
        if not filas:
            return None
        id_, nombre, eleccion, version, partidos, transferencias, reparto, supuestos = filas[0]
        return EscenarioLeido(
            id_, nombre, eleccion, version, tuple(partidos), _json(transferencias), reparto, supuestos
        )

    def resultados_escenario(self, campana_id: int, escenario_id: int) -> list[ResultadoLeido]:
        return [
            ResultadoLeido(nivel, clave, nombre, gana, Decimal(str(margen)), estimado)
            for nivel, clave, nombre, gana, margen, estimado in _filas(
                RESULTADOS_ESCENARIO_SQL, [campana_id, escenario_id]
            )
        ]

    def fuentes(self, version_ids: Iterable[int]) -> list[Fuente]:
        ids = sorted(set(version_ids))
        if not ids:
            return []
        return [Fuente(*f) for f in _filas(FUENTES_SQL, [ids])]

    # ------------------------------------------------------------------ resumen informativo (E11, sesión 3)

    def temas_citables(self, cve_ent: str) -> list[str]:
        return [n for (n,) in _filas(TEMAS_CITABLES_SQL, [cve_ent])]

    def discurso(self, cvegeo: str) -> DiscursoLeido:
        """Por la capa de aplicación de entorno (ADR-039); el conteo por actor sale de los de cada tema."""
        d = discurso_entorno.discurso_del_municipio(cvegeo)
        por_actor: dict[str, list[int]] = {}
        for tema in d.temas:
            for a in tema.actores:
                cuenta = por_actor.setdefault(a.actor.nombre, [0, 0])
                cuenta[0] += a.afirmaciones
                cuenta[1] += a.en_medio_propio
        return DiscursoLeido(
            afirmaciones=d.afirmaciones,
            documentos=d.documentos,
            en_medio_propio=d.en_medio_propio,
            primera=d.primera_fecha,
            ultima=d.ultima_fecha,
            actores=tuple(
                ActorDiscurso(n, a, p)
                for n, (a, p) in sorted(por_actor.items(), key=lambda x: (-x[1][0], x[0]))
            ),
            temas=tuple((x.descripcion, x.afirmaciones) for x in d.temas),
            citas=tuple(
                CitaDiscurso(
                    actor=a.actor.nombre,
                    texto=a.texto,
                    forma=a.forma,
                    tipo=a.tipo,
                    medio=a.documento.medio,
                    medio_propio=a.documento.medio_propio,
                    fecha=a.documento.fecha,
                    localizador=a.localizador,
                    enlace=a.documento.url or None,
                )
                for a in d.recientes
            ),
        )

    def demanda(self, campana_id: int, cvegeo: str, hoy: date) -> DemandaMunicipioLeida:
        """Por la capa de aplicación de gira: el municipio dentro de la demanda estatal del periodo."""
        d = consultas_gira.demanda_estatal(None, hoy, campana_id)
        grupo = next((g for g in d.demanda.por_municipio if g.clave == cvegeo), None)
        return DemandaMunicipioLeida(
            meses=d.meses,
            desde=d.desde,
            hasta=d.hasta,
            documentos=grupo.documentos if grupo else 0,
            en_medio_propio=grupo.en_medio_propio if grupo else 0,
            temas=tuple(
                DemandaTemaLeida(d.nombres_temas.get(c.clave, c.clave), c.documentos, c.en_medio_propio)
                for c in (grupo.detalle if grupo else ())
            ),
        )

    def visitas(self, campana_id: int, cvegeo: str) -> VisitasLeidas:
        """Las del candidato de la campaña (encabeza o acompaña), de todo lo registrado."""
        cfg = configuracion.campana(campana_id)
        actor = None
        if cfg is not None and cfg.candidato_actor_id is not None:
            actor = next(
                (a for a in catalogo_actores.catalogo().values() if a.id == cfg.candidato_actor_id), None
            )
        v = consultas_gira.visitas_estado(actor.clave if actor else None, cvegeo)
        temas = dict(_filas("SELECT clave, descripcion FROM oro.tema_discurso", []))
        return VisitasLeidas(
            actor=actor.nombre if actor else None,
            visitas=tuple(
                VisitaInformativa(
                    fecha=x.visita.fecha,
                    fecha_es_publicacion=x.visita.fecha_es_publicacion,
                    tipo=x.visita.tipo,
                    medio=x.visita.medio,
                    medio_propio=x.visita.medio_propio,
                    temas=tuple(temas.get(k, k) for k, _ in x.temas),
                )
                for x in v.visitas
            ),
        )
