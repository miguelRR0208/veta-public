"""Caso de uso: recálculo por campaña de segmentos, prioridad y escenarios (RF-G-04, RF-M1-07, RF-M1-13; E4).

- **Cuándo:** con cada versión de la configuración (`campana.configuracion_cambiada`), con datos públicos
  nuevos (electoral, lista nominal, indicadores) y con la cobertura (`gira.cobertura_actualizada`). Un evento
  de configuración viejo no hace nada: la versión vigente también llega.
- **Idempotencia:** la clave es la versión de los parámetros, las versiones de los datos (elecciones de
  referencia, lista nominal, indicadores de necesidad, cobertura) y las alianzas vigentes. Si es la misma que
  la guardada, no se recalcula.
- **Votos:** con `proporcional` se leen los resultados ya repartidos (`lectura.resultado_territorio`); con
  `iguales` se reparte de nuevo desde las casillas (decisión G).
- **Segmentos** por sección y por municipio; el municipio con sus propios agregados (decisión D).
- **Prioridad** por municipio del estado: los cuatro componentes, el índice (si falta uno no hay índice y se
  dice cuál) y la afinidad temática con los ámbitos de los indicadores de necesidad (decisión J).
- **Escenarios** guardados de la campaña: por sección, municipio y estado.

Al terminar un recálculo publica `territorial.prioridad_actualizada` (E11), así que corre dentro de la
transacción de quien llama (el outbox lo exige). Corre en el contexto de seguridad de quien llama. Todo
describe patrones agregados de resultados publicados: no es pronóstico ni encuesta (R10, R11).
"""

import json
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from typing import Protocol

from veta.compartido.eventos import EventoDominio
from veta.compartido.periodos import desde_meses
from veta.plataforma.aplicacion import alianzas, configuracion, operacion
from veta.territorial.aplicacion.actualizar_resultados import RepositorioResultados, filas_de_eleccion
from veta.territorial.aplicacion.ligar_partidos import ligar_partidos
from veta.territorial.dominio import prioridad as dp
from veta.territorial.dominio.bloques import (
    INDEPENDIENTE,
    coaliciones_en_siglas,
    contendientes,
    partidos_de_campana,
)
from veta.territorial.dominio.escenarios import Escenario, evaluar
from veta.territorial.dominio.resultados import ResultadoAgregado
from veta.territorial.dominio.segmentacion import Referencia, ResultadoReferencia, combinar, segmentar
from veta.territorial.puertos.recalculo import (
    CoberturaLeida,
    EscenarioGuardado,
    FilaEscenario,
    FilaPrioridad,
    FilaSegmento,
    RepositorioRecalculo,
    ResultadoTerritorial,
)


class RepositorioCalculo(RepositorioRecalculo, RepositorioResultados, Protocol):
    """Lo que el recálculo lee y escribe, más las elecciones y sus casillas (para repartir con `iguales`)."""


# E11, sesión 3 (decisión 7): al terminar un recálculo (no si la clave era la misma) para que `hallazgos`
# corra la regla `prioritario_sin_atencion` con la prioridad nueva.
EVENTO_PRIORIDAD = "territorial.prioridad_actualizada"
NIVELES_SEGMENTO = ("seccion", "municipio")
NIVELES_ESCENARIO = ("estado", "municipio", "seccion")


@dataclass(frozen=True)
class ResultadoRecalculo:
    parametros_id: int | None
    clave: str
    segmentos: int
    prioridades: int
    escenarios: int
    recalculado: bool


def _f(valor: object) -> Fraction:
    return Fraction(str(valor))


def referencia_de(r: ResultadoAgregado, estimado: bool) -> ResultadoReferencia:
    votos = {
        **r.reparto.por_partido,
        **{k: Fraction(v) for k, v in r.reparto.otros.items() if k.startswith(INDEPENDIENTE)},
    }
    return ResultadoReferencia(votos, r.reparto.total(), r.participacion, estimado)


def resultados_de_eleccion(
    eleccion_id: int, regla: str, repo: RepositorioCalculo
) -> list[ResultadoTerritorial]:
    if regla == "proporcional":
        return repo.resultados_publicados(eleccion_id)
    eleccion = next((e for e in repo.elecciones() if e.id == eleccion_id), None)
    if eleccion is None:
        return []
    return [
        ResultadoTerritorial(f.nivel, f.clave, f.municipio, referencia_de(f.resultado, f.estimado))
        for f in filas_de_eleccion(eleccion, repo.casillas_de_eleccion(eleccion_id), regla)
        if f.nivel in NIVELES_ESCENARIO
    ]


def _solo_contendientes(r: ResultadoReferencia, partidos: frozenset[str]) -> ResultadoReferencia:
    return ResultadoReferencia(
        contendientes(r.votos, partidos), r.votacion_total, r.participacion, r.estimado
    )


def segmentos(
    referencias: Sequence[tuple[int, Fraction]],
    por_eleccion: Mapping[int, Sequence[ResultadoTerritorial]],
    campana: frozenset[str],
    coaliciones: Sequence[frozenset[str]],
    margen: Fraction,
    listas: tuple[Mapping[str, int], Mapping[str, int]],
) -> list[FilaSegmento]:
    indice: dict[int, dict[tuple[str, str], ResultadoTerritorial]] = {
        e: {(r.nivel, r.clave): r for r in filas if r.nivel in NIVELES_SEGMENTO}
        for e, filas in por_eleccion.items()
    }
    llaves = sorted({llave for filas in indice.values() for llave in filas})
    salida: list[FilaSegmento] = []
    for nivel, clave in llaves:
        presentes = [indice.get(e, {}).get((nivel, clave)) for e, _ in referencias]
        combinado = combinar(
            [
                Referencia(peso, r.resultado if r is not None else None)
                for (_, peso), r in zip(referencias, presentes, strict=True)
            ],
            campana,
            coaliciones,
        )
        if combinado is None:
            continue
        municipio = next((r.municipio for r in presentes if r is not None and r.municipio), None)
        lista = (listas[0] if nivel == "seccion" else listas[1]).get(clave)
        salida.append(FilaSegmento(nivel, clave, municipio, lista, segmentar(combinado, margen, lista)))
    return salida


def prioridades(
    municipios: Sequence[str],
    segmentos_municipio: Mapping[str, FilaSegmento],
    listas_municipio: Mapping[str, int],
    necesidad_por_indicador: Mapping[str, Mapping[str, Fraction]],
    ambitos: Mapping[str, str],
    cobertura: Mapping[str, CoberturaLeida],
    parametros: configuracion.Parametros,
    quejas: Mapping[str, int] | None = None,
) -> list[FilaPrioridad]:
    valores_segmento = {k: _f(v) for k, v in parametros.valor_segmento.items()}
    valores_atencion = {k: _f(v) for k, v in parametros.valor_atencion.items()}
    pesos = {
        "oportunidad": _f(parametros.peso_oportunidad),
        "peso_electoral": _f(parametros.peso_electoral),
        "necesidad": _f(parametros.peso_necesidad),
        "deficit_atencion": _f(parametros.peso_atencion),
        "quejas": _f(parametros.peso_quejas),
    }
    documentos_quejas = dict(quejas or {})
    valores_quejas = dp.quejas(documentos_quejas, municipios)
    pesos_electorales = dp.peso_electoral(
        {m: listas_municipio[m] for m in municipios if m in listas_municipio}
    )
    salida: list[FilaPrioridad] = []
    for m in municipios:
        seg = segmentos_municipio.get(m)
        por_indicador = {i: valores.get(m) for i, valores in necesidad_por_indicador.items()}
        if por_indicador:
            necesidad, marcada = dp.necesidad(por_indicador)
        else:
            necesidad, marcada = None, True
        cob = cobertura.get(m)
        componentes = dp.Componentes(
            oportunidad=dp.oportunidad(seg.segmentacion.segmento if seg else None, valores_segmento),
            peso_electoral=pesos_electorales.get(m),
            necesidad=necesidad,
            deficit_atencion=dp.deficit_atencion(cob.clasificacion if cob else None, valores_atencion),
            quejas=valores_quejas.get(m, Fraction(0)),
        )
        presentes = {i: v for i, v in por_indicador.items() if v is not None}
        afinidad = (
            dp.afinidad(
                dp.necesidad_por_grupo(presentes, ambitos),
                cob.ambitos_propuesta,
                parametros.temas_afinidad,
                parametros.umbral_debilidad,
            )
            if cob is not None
            else None
        )
        salida.append(
            FilaPrioridad(
                cvegeo=m,
                segmento=seg.segmentacion.segmento if seg else None,
                componentes=componentes,
                necesidad_marcada=marcada,
                indice=dp.indice(componentes, pesos),
                afinidad=afinidad,
                cobertura=cob,
                estimado=bool(seg and seg.segmentacion.combinado.estimado),
                incompleto=bool(seg and seg.segmentacion.combinado.incompleto),
                quejas_documentos=documentos_quejas.get(m, 0),
            )
        )
    return salida


def _percentiles(
    repo: RepositorioCalculo, campana_id: int, municipios: Sequence[str]
) -> tuple[dict[str, dict[str, Fraction]], dict[str, str]]:
    por_indicador: dict[str, dict[str, Fraction]] = {}
    ambitos: dict[str, str] = {}
    for indicador in repo.indicadores_de_necesidad(campana_id):
        if indicador.sentido not in dp.SENTIDOS:
            continue
        valores = {
            m: v
            for m, v in repo.valores_municipales(indicador.clave).items()
            if v is not None and m in municipios
        }
        por_indicador[indicador.clave] = dp.percentiles(valores, indicador.sentido)
        if indicador.ambito:
            ambitos[indicador.clave] = indicador.ambito
    return por_indicador, ambitos


def recalcular(
    campana_id: int,
    *,
    repo: RepositorioCalculo,
    parametros_id_evento: int | None = None,
    forzar: bool = False,
    hoy: date | None = None,
) -> ResultadoRecalculo | None:
    campana = configuracion.campana(campana_id)
    if campana is None:
        return None
    version = configuracion.vigentes(campana_id)
    if parametros_id_evento is not None and version.id is not None and parametros_id_evento < version.id:
        return None
    p = version.parametros
    desde_quejas = desde_meses(p.meses_demanda, hoy or date.today())
    referencias = repo.referencias(campana_id)
    coaliciones_actores = alianzas.coaliciones_vigentes(hoy or date.today())
    # Sin la liga partido ↔ actor no hay partidos de la campaña (ni segmentos ni prioridad): se completa por
    # clave antes de leerla. Lo ligado a mano no se toca (7 dic 2026).
    ligar_partidos(repo)
    por_actor = repo.partidos_por_actor()
    propios = partidos_de_campana(campana.partido_actor_id, coaliciones_actores, por_actor)
    coaliciones = coaliciones_en_siglas(coaliciones_actores, por_actor)
    clave = json.dumps(
        {
            "parametros": version.id,
            "datos": repo.versiones_de_datos(campana_id, [e for e, _ in referencias]),
            "campana": sorted(propios),
            "coaliciones": [sorted(c) for c in coaliciones],
            "quejas_desde": desde_quejas.isoformat() if desde_quejas else None,
        },
        sort_keys=True,
    )
    if not forzar and repo.clave_guardada(campana_id) == clave:
        return ResultadoRecalculo(version.id, clave, 0, 0, 0, recalculado=False)

    partidos = repo.claves_de_partidos()
    por_eleccion = {
        e: [
            ResultadoTerritorial(r.nivel, r.clave, r.municipio, _solo_contendientes(r.resultado, partidos))
            for r in resultados_de_eleccion(e, p.reparto_combinaciones, repo)
        ]
        for e, _ in referencias
    }
    listas = repo.listas_nominales(campana.cve_ent)
    filas_segmento = (
        segmentos(
            referencias,
            por_eleccion,
            propios,
            coaliciones,
            _f(p.margen_disputa),
            (listas.por_seccion, listas.por_municipio),
        )
        if propios
        else []
    )
    municipios = repo.municipios(campana.cve_ent)
    necesidad, ambitos = _percentiles(repo, campana_id, municipios)
    filas_prioridad = prioridades(
        municipios,
        {f.clave: f for f in filas_segmento if f.nivel == "municipio"},
        listas.por_municipio,
        necesidad,
        ambitos,
        repo.cobertura(campana_id),
        p,
        repo.quejas(campana.cve_ent, desde_quejas),
    )
    repo.guardar(campana_id, version.id, clave, filas_segmento, filas_prioridad)
    escenarios = evaluar_escenarios(campana_id, repo=repo, parametros_id=version.id, coaliciones=coaliciones)
    operacion.publicar(
        EventoDominio(
            EVENTO_PRIORIDAD,
            {"campana_id": campana_id, "parametros_id": version.id, "prioridades": len(filas_prioridad)},
            # Cada recálculo es un aviso nuevo aunque la clave se repita (con `forzar`).
            f"prioridad:{campana_id}:{secrets.token_hex(8)}",
        )
    )
    return ResultadoRecalculo(
        version.id, clave, len(filas_segmento), len(filas_prioridad), escenarios, recalculado=True
    )


def evaluar_escenarios(
    campana_id: int,
    *,
    repo: RepositorioCalculo,
    parametros_id: int | None,
    coaliciones: Sequence[frozenset[str]],
    solo: int | None = None,
) -> int:
    """Resultados de los escenarios guardados de la campaña (o solo de uno). Devuelve cuántos evaluó."""
    partidos = repo.claves_de_partidos()
    cuantos = 0
    for guardado in repo.escenarios(campana_id):
        if solo is not None and guardado.id != solo:
            continue
        repo.guardar_resultado_escenario(
            campana_id, guardado.id, parametros_id, *evaluar_guardado(guardado, repo, partidos, coaliciones)
        )
        cuantos += 1
    return cuantos


def evaluar_guardado(
    guardado: EscenarioGuardado,
    repo: RepositorioCalculo,
    partidos: frozenset[str],
    coaliciones: Sequence[frozenset[str]],
) -> tuple[list[str], list[FilaEscenario]]:
    escenario = Escenario(frozenset(guardado.partidos), guardado.transferencias, guardado.reparto)
    rivales: set[str] = set()
    filas: list[FilaEscenario] = []
    for r in resultados_de_eleccion(guardado.eleccion_id, guardado.reparto, repo):
        votos = contendientes(r.resultado.votos, partidos)
        resultado = evaluar(votos, escenario, coaliciones, estimado=r.resultado.estimado)
        if resultado.primer_rival:
            rivales.add(resultado.primer_rival)
        filas.append(FilaEscenario(r.nivel, r.clave, resultado))
    return sorted(rivales), filas
