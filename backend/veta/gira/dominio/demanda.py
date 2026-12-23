"""Demanda ciudadana de todo el estado (RF-M2-04, UI-14; E11): reglas puras.

La demanda es una señal de quien publica, nunca una encuesta (R10, R11): cada cifra es un número de
documentos distintos de todos los medios, incluido el medio propio (C-19, decisión del usuario del
13 nov 2026: son medios de comunicación y quitarlos sería perder información); `en_medio_propio` se sigue
calculando como dato. No hay nombres de personas (R5). Con 58
municipios, los conteos por municipio y tema serán casi siempre 0, 1 o 2: se muestran siempre los absolutos,
sin mínimo para entrar al ranking (decisión del 12 nov); empates por documentos y luego por clave.

**Cruce con un indicador oficial (decisión del 12 nov):** cada tema puede tener uno o más indicadores por
campaña (`campana.indicador_demanda`). Un municipio es **desfavorable** en un indicador si está en el quintil
más adverso del estado según el `sentido` del indicador (empates incluidos). Hay **coincidencia** cuando el
municipio suma al menos `minimo_documentos_dolor` documentos sobre el tema (de cualquier medio, C-19) y es
desfavorable en un indicador del tema. Describe que dos cosas ocurren en el mismo lugar; no afirma causa
(falacia ecológica, R11).
"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

SENTIDOS = ("mas_es_peor", "mas_es_mejor")
NOTA_R10 = (
    "Señal de quien publica (notas y transcripciones públicas), no encuesta ni medición de opinión. "
    "Cada cifra es un número de documentos de todos los medios, incluido el medio propio."
)
NOTA_CRUCE = (
    "Coincidencia en el mismo municipio entre las quejas publicadas y un indicador oficial adverso: "
    "describe un patrón agregado, no una causa."
)


class DemandaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class SenalLeida:
    """Una fila de `lectura.demanda_municipio`: municipio, tema, tipo de señal y documento."""

    cvegeo: str
    tema: str
    tipo: str
    documento_id: int
    fecha: date
    medio_propio: bool


@dataclass(frozen=True)
class Cuenta:
    clave: str
    documentos: int
    en_medio_propio: int

    @property
    def independientes(self) -> int:
        return self.documentos - self.en_medio_propio


@dataclass(frozen=True)
class Grupo:
    """Un tema con sus municipios, o un municipio con sus temas."""

    clave: str
    documentos: int
    en_medio_propio: int
    detalle: tuple[Cuenta, ...]


@dataclass(frozen=True)
class DemandaEstatal:
    documentos: int
    en_medio_propio: int
    municipios: int
    por_tema: tuple[Grupo, ...]
    por_municipio: tuple[Grupo, ...]


def _contar(docs: Mapping[int, bool]) -> tuple[int, int]:
    return len(docs), sum(1 for propio in docs.values() if propio)


def _ordenar(grupos: Iterable[Grupo]) -> tuple[Grupo, ...]:
    return tuple(sorted(grupos, key=lambda g: (-g.documentos, g.clave)))


def _cuentas(por_clave: Mapping[str, Mapping[int, bool]]) -> tuple[Cuenta, ...]:
    cuentas = [Cuenta(k, *_contar(d)) for k, d in por_clave.items()]
    return tuple(sorted(cuentas, key=lambda c: (-c.documentos, c.clave)))


def agregar(
    senales: Iterable[SenalLeida], desde: date | None = None, hasta: date | None = None
) -> DemandaEstatal:
    """Rankings de temas por municipio y de municipios por tema, en documentos distintos."""
    total: dict[int, bool] = {}
    tema_mun: dict[str, dict[str, dict[int, bool]]] = {}
    mun_tema: dict[str, dict[str, dict[int, bool]]] = {}
    for s in senales:
        if (desde and s.fecha < desde) or (hasta and s.fecha > hasta):
            continue
        total[s.documento_id] = s.medio_propio
        tema_mun.setdefault(s.tema, {}).setdefault(s.cvegeo, {})[s.documento_id] = s.medio_propio
        mun_tema.setdefault(s.cvegeo, {}).setdefault(s.tema, {})[s.documento_id] = s.medio_propio

    def grupos(indice: Mapping[str, Mapping[str, Mapping[int, bool]]]) -> tuple[Grupo, ...]:
        salida = []
        for clave, por_otro in indice.items():
            docs: dict[int, bool] = {}
            for d in por_otro.values():
                docs.update(d)
            salida.append(Grupo(clave, *_contar(docs), _cuentas(por_otro)))
        return _ordenar(salida)

    return DemandaEstatal(*_contar(total), len(mun_tema), grupos(tema_mun), grupos(mun_tema))


def desfavorables(valores: Mapping[str, Fraction | None], sentido: str) -> frozenset[str]:
    """Municipios en el quintil más adverso (el 20 % redondeado hacia arriba), empates incluidos."""
    if sentido not in SENTIDOS:
        raise DemandaInvalida(f"Un indicador con sentido «{sentido}» no tiene lado adverso")
    presentes = {c: v for c, v in valores.items() if v is not None}
    if not presentes:
        return frozenset()
    adversos = sorted(presentes.values(), reverse=(sentido == "mas_es_peor"))
    corte = adversos[math.ceil(len(adversos) / 5) - 1]
    if sentido == "mas_es_peor":
        return frozenset(c for c, v in presentes.items() if v >= corte)
    return frozenset(c for c, v in presentes.items() if v <= corte)


@dataclass(frozen=True)
class IndicadorDelTema:
    tema: str
    indicador: str  # clave del indicador (p. ej. I-050.PCN_VPH_AGUADV)
    nombre: str
    sentido: str
    periodo: str | None
    valores: Mapping[str, Fraction | None]


@dataclass(frozen=True)
class FilaCruce:
    cvegeo: str
    tema: str
    indicador: str
    documentos: int
    en_medio_propio: int
    valor: Fraction | None
    desfavorable: bool
    coincide: bool


def cruzar(
    demanda: DemandaEstatal, indicadores: Iterable[IndicadorDelTema], minimo_documentos: int
) -> tuple[FilaCruce, ...]:
    """Para cada tema con indicador, cada municipio con demanda del tema frente al valor del indicador.

    `coincide` = al menos `minimo_documentos` documentos (de cualquier medio, C-19) y el municipio en el
    quintil adverso."""
    if minimo_documentos < 1:
        raise DemandaInvalida("El mínimo de documentos de una coincidencia es al menos uno")
    por_tema = {g.clave: g for g in demanda.por_tema}
    filas = []
    for ind in indicadores:
        grupo = por_tema.get(ind.tema)
        if grupo is None:
            continue
        malos = desfavorables(ind.valores, ind.sentido)
        for c in grupo.detalle:
            desf = c.clave in malos
            filas.append(
                FilaCruce(
                    cvegeo=c.clave,
                    tema=ind.tema,
                    indicador=ind.indicador,
                    documentos=c.documentos,
                    en_medio_propio=c.en_medio_propio,
                    valor=ind.valores.get(c.clave),
                    desfavorable=desf,
                    coincide=desf and c.documentos >= minimo_documentos,
                )
            )
    return tuple(sorted(filas, key=lambda f: (f.tema, f.indicador, -f.documentos, f.cvegeo)))


def leer_por_omision(lineas: Iterable[Mapping[str, str]]) -> tuple[tuple[str, str], ...]:
    """Semilla `catalogos/indicador_demanda_por_omision.csv` (tema, indicador): pares sin repetir."""
    pares: list[tuple[str, str]] = []
    for i, fila in enumerate(lineas, start=2):
        tema, indicador = (fila.get("tema") or "").strip(), (fila.get("indicador") or "").strip()
        if not tema or not indicador:
            raise DemandaInvalida(f"Línea {i}: faltan el tema o el indicador")
        if (tema, indicador) in pares:
            raise DemandaInvalida(f"Línea {i}: el par {tema}–{indicador} se repite")
        pares.append((tema, indicador))
    return tuple(pares)
