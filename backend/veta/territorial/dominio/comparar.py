"""Dominio: el comparador de municipios (E7, Sesión 3, RF-M1-05, UI-05, Q10, R11).

El comparador muestra los mismos indicadores y periodos para cada territorio. Recibe todas las cifras
de cada territorio (no solo la más reciente) y elige, por indicador, el periodo y la versión
metodológica que comparten más territorios (el más reciente si hay empate): dos cifras de periodos o
metodologías distintas nunca se mezclan. Un territorio que no tiene cifra en ese periodo queda como
sin dato y el motivo dice cuál es su cifra más reciente. Un indicador que solo existe a nivel estatal
se muestra como dato estatal, nunca como dato municipal (Q10). Cada cifra lleva su fuente, su fecha de
corte y sus marcas de calidad (precisión baja, cuestionado, ruptura…), siempre visibles (R11, RF-M1-09).
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from .ruptura import marcas_visibles

MIN_TERRITORIOS = 2
MAX_TERRITORIOS = 4


@dataclass(frozen=True)
class ValorComparado:
    territorio: str
    valor: Decimal | None
    presentacion: str  # municipal | estatal | sin_dato
    motivo: str | None = None
    fecha_corte: str | None = None
    fuente: str | None = None
    marcas: tuple[str, ...] = ()


@dataclass(frozen=True)
class FilaComparada:
    indicador: str
    periodo: str | None
    es_estatal: bool
    valores: tuple[ValorComparado, ...]
    motivo: str | None = None


def _marcas(cifra: Any) -> tuple[str, ...]:
    """Las marcas del dato más `precision_baja` si su CV lo pide; nunca se oculta una cifra dudosa."""
    return marcas_visibles(cv=cifra.cv, confiabilidad=None, marcas=cifra.marcas)


def _grupo_comun(entradas: list[dict[str, Any]]) -> tuple[str, str]:
    """(periodo, versión metodológica) que comparten más territorios; el más reciente si hay empate."""
    territorios_por_grupo: dict[tuple[str, str], set[str]] = {}
    for entrada in entradas:
        grupo = (entrada["periodo"], entrada["version"])
        territorios_por_grupo.setdefault(grupo, set()).add(entrada["cvegeo"])
    return max(territorios_por_grupo, key=lambda g: (len(territorios_por_grupo[g]), g))


def _valor(cifra: Any, *, estatal: bool) -> ValorComparado:
    return ValorComparado(
        territorio=cifra.cvegeo,
        valor=cifra.valor,
        presentacion="estatal" if estatal else "municipal",
        fecha_corte=str(cifra.fecha_corte) if cifra.fecha_corte else None,
        fuente=cifra.fuente,
        marcas=_marcas(cifra),
    )


def _motivo_sin_cifra(
    entradas_del_territorio: list[dict[str, Any]], grupo: tuple[str, str], motivo_semilla: str | None
) -> str | None:
    """Por qué un territorio no trae cifra en el grupo elegido, sin esconder la que sí tiene."""
    if not entradas_del_territorio:
        return motivo_semilla
    periodo, _ = grupo
    ultima = max(entradas_del_territorio, key=lambda e: (e["periodo"], e["version"]))
    if ultima["periodo"] == periodo:
        return f"Solo hay cifra de {periodo} con otra metodología ({ultima['version']}), no comparable"
    return f"No hay cifra de {periodo}; su cifra más reciente es de {ultima['periodo']}"


def comparar(
    territorios: list[str],
    cifras: dict[str, list[Any]],
    estatales: list[Any],
    sin_dato: list[dict[str, Any]] | None = None,
) -> list[FilaComparada]:
    """Las filas del comparador para unos territorios, con el mismo periodo y metodología por fila.

    `cifras` son todas las cifras de cada territorio (cada una con indicador, cvegeo, periodo, valor,
    marcas, fuente y fecha_corte; puede haber varios periodos por indicador); `estatales`, las cifras
    del estado como contexto; `sin_dato`, las filas de la semilla de sin dato municipal (indicador y
    motivo) para los indicadores sin cifras.
    """
    if not MIN_TERRITORIOS <= len(territorios) <= MAX_TERRITORIOS:
        raise ValueError(f"el comparador pide entre {MIN_TERRITORIOS} y {MAX_TERRITORIOS} territorios")
    if len(set(territorios)) != len(territorios):
        raise ValueError("los territorios del comparador no pueden estar repetidos")
    motivos = {f["indicador"]: f.get("motivo") for f in (sin_dato or [])}
    por_indicador: dict[str, list[dict[str, Any]]] = {}
    for cvegeo in territorios:
        for cifra in cifras.get(cvegeo, []):
            por_indicador.setdefault(cifra.indicador, []).append(
                {
                    "cvegeo": cvegeo,
                    "periodo": cifra.periodo,
                    "version": cifra.metodologia_version,
                    "cifra": cifra,
                }
            )
    estatales_por_indicador: dict[str, Any] = {}
    for cifra in estatales:
        actual = estatales_por_indicador.get(cifra.indicador)
        if actual is None or cifra.periodo > actual.periodo:
            estatales_por_indicador[cifra.indicador] = cifra  # la más reciente, sin depender del orden
    claves = sorted(set(por_indicador) | set(estatales_por_indicador) | set(motivos))
    filas: list[FilaComparada] = []
    for clave in claves:
        motivo = motivos.get(clave)
        if clave in por_indicador:
            entradas = por_indicador[clave]
            grupo = _grupo_comun(entradas)
            elegidas = {e["cvegeo"]: e["cifra"] for e in entradas if (e["periodo"], e["version"]) == grupo}
            valores = tuple(
                _valor(elegidas[cvegeo], estatal=False)
                if cvegeo in elegidas
                else ValorComparado(
                    territorio=cvegeo,
                    valor=None,
                    presentacion="sin_dato",
                    motivo=_motivo_sin_cifra([e for e in entradas if e["cvegeo"] == cvegeo], grupo, motivo),
                )
                for cvegeo in territorios
            )
            filas.append(
                FilaComparada(
                    indicador=clave, periodo=grupo[0], es_estatal=False, valores=valores, motivo=motivo
                )
            )
        elif clave in estatales_por_indicador:
            cifra = estatales_por_indicador[clave]
            valores = tuple(
                ValorComparado(
                    territorio=cvegeo,
                    valor=cifra.valor,
                    presentacion="estatal",
                    fecha_corte=str(cifra.fecha_corte) if cifra.fecha_corte else None,
                    fuente=cifra.fuente,
                    marcas=_marcas(cifra),
                )
                for cvegeo in territorios
            )
            filas.append(
                FilaComparada(
                    indicador=clave, periodo=cifra.periodo, es_estatal=True, valores=valores, motivo=motivo
                )
            )
        else:
            # Pedido pero sin cifras en ningún lado: sin dato con su motivo, nunca se esconde.
            valores = tuple(
                ValorComparado(territorio=cvegeo, valor=None, presentacion="sin_dato", motivo=motivo)
                for cvegeo in territorios
            )
            filas.append(
                FilaComparada(indicador=clave, periodo=None, es_estatal=False, valores=valores, motivo=motivo)
            )
    return filas
