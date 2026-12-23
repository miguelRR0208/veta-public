"""Consultas del tablero de Panorama (dic 2026): un indicador en los 58 municipios y la evolución.

El tablero dibuja con los mismos datos de `lectura` que el mapa y la ficha; aquí solo se juntan de otra forma.

- **Todos los municipios por indicador:** la cifra vigente de cada municipio, con su nombre (el mapa la da con
  geometría; el tablero no la necesita) y, si se pide, la serie de cada uno.
- **Evolución de un territorio:** la serie de cada indicador elegido, con el valor estatal de cada periodo.

Una serie solo une periodos con la **misma metodología que la cifra vigente** (R11): un cambio de método no se
dibuja como si fuera un cambio en el territorio. Lo que se omite por eso se cuenta en `periodos_omitidos`.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from veta.territorial.aplicacion.consultas_lectura import NoEncontrado, _indicador
from veta.territorial.puertos.lectura import (
    CifraLeida,
    IndicadorLeido,
    LectorLectura,
    TerritorioResumen,
)

ENTIDAD = "32"
#: Las gráficas que el tablero dibuja a la vez (decisión del 7 dic 2026); la API no pide más series que eso.
TOPE_INDICADORES = 12
LIMITE_TERRITORIOS = 100


@dataclass(frozen=True)
class PuntoSerie:
    periodo: str
    valor: Decimal | None
    valor_estatal: Decimal | None


@dataclass(frozen=True)
class Serie:
    metodologia_version: str | None
    puntos: tuple[PuntoSerie, ...]
    periodos_omitidos: int = 0


@dataclass(frozen=True)
class MunicipioDelIndicador:
    cvegeo: str
    nombre: str
    cifra: CifraLeida | None
    serie: Serie | None


@dataclass(frozen=True)
class IndicadorPorMunicipios:
    indicador: IndicadorLeido
    municipios: tuple[MunicipioDelIndicador, ...]
    periodo: str | None
    valor_estatal: Decimal | None
    serie_estatal: Serie | None
    fuente: str | None
    fecha_corte: date | None
    metodologia_version: str | None
    marcas: dict[str, str]


@dataclass(frozen=True)
class SerieDeIndicador:
    indicador: IndicadorLeido
    serie: Serie
    fuente: str | None
    fecha_corte: date | None


def serie_con_metodologia(cifras: Iterable[CifraLeida], metodologia: str | None) -> Serie:
    """Los puntos (en el orden recibido, del más antiguo al más reciente) con esa metodología."""
    puntos: list[PuntoSerie] = []
    omitidos = 0
    for c in cifras:
        if metodologia is not None and c.metodologia_version != metodologia:
            omitidos += 1
            continue
        puntos.append(PuntoSerie(c.periodo, c.valor, c.valor_estatal))
    return Serie(metodologia, tuple(puntos), omitidos)


def _estatales(cifras: Iterable[CifraLeida], metodologia: str | None) -> Serie | None:
    """La serie del estado con la metodología de la cifra municipal (sin el estatal del estado)."""
    serie = serie_con_metodologia(cifras, metodologia)
    if not serie.puntos:
        return None
    return Serie(
        serie.metodologia_version,
        tuple(PuntoSerie(p.periodo, p.valor, None) for p in serie.puntos),
        serie.periodos_omitidos,
    )


def municipios(lector: LectorLectura) -> list[TerritorioResumen]:
    """Los municipios de la entidad, por clave (los selectores del tablero no buscan en el servidor)."""
    return [t for t in lector.buscar_territorios(None, ENTIDAD, LIMITE_TERRITORIOS) if t.nivel == "municipio"]


def indicadores_municipales(lector: LectorLectura) -> list[str]:
    """Los indicadores con cifra municipal, sin los que solo existen para el estado."""
    return sorted(lector.indicadores_con_dato_municipal())


def indicador_por_municipios(
    clave: str, lector: LectorLectura, *, con_series: bool = False
) -> IndicadorPorMunicipios:
    """Los municipios de la entidad con la cifra vigente del indicador (los que no la tienen, sin cifra)."""
    indicador = _indicador(clave, lector)
    vigentes = {c.cvegeo: c for c in lector.cifras_de_indicador(indicador.clave, "municipio")}
    muestra = next(iter(vigentes.values()), None)
    metodologia = muestra.metodologia_version if muestra is not None else None

    historicas: dict[str, list[CifraLeida]] = defaultdict(list)
    serie_estatal = None
    if con_series and muestra is not None:
        for c in lector.cifras_historicas_de_indicador(indicador.clave, "municipio"):
            historicas[c.cvegeo].append(c)
        serie_estatal = _estatales(
            lector.cifras_historicas_de_indicador(indicador.clave, "entidad"), metodologia
        )

    lista = tuple(
        MunicipioDelIndicador(
            cvegeo=t.cvegeo,
            nombre=t.nombre,
            cifra=vigentes.get(t.cvegeo),
            serie=serie_con_metodologia(historicas.get(t.cvegeo, []), metodologia) if con_series else None,
        )
        for t in municipios(lector)
    )
    presentes = sorted({m for c in vigentes.values() for m in c.marcas})
    nombres = lector.nombres_de_marcas() if presentes else {}
    return IndicadorPorMunicipios(
        indicador=indicador,
        municipios=lista,
        periodo=muestra.periodo if muestra is not None else None,
        valor_estatal=muestra.valor_estatal if muestra is not None else None,
        serie_estatal=serie_estatal,
        fuente=muestra.fuente if muestra is not None else None,
        fecha_corte=muestra.fecha_corte if muestra is not None else None,
        metodologia_version=metodologia,
        marcas={m: nombres.get(m, m) for m in presentes},
    )


def series_de_territorio(cvegeo: str, claves: list[str], lector: LectorLectura) -> list[SerieDeIndicador]:
    """La evolución de cada indicador pedido en el territorio, en el orden pedido.

    Hasta `TOPE_INDICADORES` a la vez. Un indicador sin cifras en el territorio se omite.
    """
    if not claves:
        raise ValueError("Pide al menos un indicador")
    if len(claves) > TOPE_INDICADORES:
        raise ValueError(f"Se piden {len(claves)} indicadores; el máximo es {TOPE_INDICADORES}")
    if lector.territorio(cvegeo) is None:
        raise NoEncontrado(f"El territorio {cvegeo} no está en el catálogo")
    indicadores = [_indicador(c, lector) for c in dict.fromkeys(claves)]
    # Del más reciente al más antiguo dentro de cada indicador (contrato del puerto).
    por_indicador: dict[str, list[CifraLeida]] = defaultdict(list)
    for c in lector.cifras_historicas_de_territorio(cvegeo):
        por_indicador[c.indicador].append(c)
    salida = []
    for indicador in indicadores:
        cifras = por_indicador.get(indicador.clave)
        if not cifras:
            continue
        vigente = cifras[0]
        salida.append(
            SerieDeIndicador(
                indicador=indicador,
                serie=serie_con_metodologia(reversed(cifras), vigente.metodologia_version),
                fuente=vigente.fuente,
                fecha_corte=vigente.fecha_corte,
            )
        )
    return salida


__all__ = [
    "TOPE_INDICADORES",
    "IndicadorPorMunicipios",
    "MunicipioDelIndicador",
    "NoEncontrado",
    "PuntoSerie",
    "Serie",
    "SerieDeIndicador",
    "indicador_por_municipios",
    "indicadores_municipales",
    "municipios",
    "serie_con_metodologia",
    "series_de_territorio",
]
