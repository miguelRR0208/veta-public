"""Población urbana y rural del Censo 2020 desde el ITER (E13, sesión 4; tarjeta «urbana» de «Mi estado»).

Regla del INEGI: una localidad es **rural** si tiene menos de 2,500 habitantes. Se calcula para la entidad y
para cada municipio con el mismo archivo:

- total: la población publicada en el renglón del territorio (LOC 0000; MUN 000 es la entidad);
- urbana: la suma de las localidades con 2,500 habitantes o más;
- rural: total menos urbana. Así entran en lo rural las localidades con población reservada y los agregados
  de una y dos viviendas (LOC 9998 y 9999), que siempre son pequeños, sin inventar su población.
- porcentajes con dos decimales (redondeo comercial); se publican como cálculo propio.

Todo o nada: si falta un total, si no se puede leer o si la suma de los municipios no da el total de la
entidad, no sale ningún agregado (oro exige el universo municipal completo) y se avisa. Las localidades se
cargan igual. Lectura pura, sin Django.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

UMBRAL_URBANO = 2500
LOC_TOTAL = "0000"
NO_LOCALIDADES = frozenset({"0000", "9998", "9999"})
MUN_ENTIDAD = "000"
VARIABLES = ("pob_urbana", "pob_rural", "pct_urbana", "pct_rural")
_CENTESIMA = Decimal("0.01")


@dataclass(frozen=True)
class RenglonIter:
    """Lo que el cálculo necesita de un renglón del ITER (`pobtot` nulo si es reservado o ilegible)."""

    fila: int
    entidad: str
    municipio: str
    localidad: str
    pobtot: int | None


@dataclass(frozen=True)
class AgregadoAmbito:
    fila: int  # renglón del total del territorio en el archivo (LOC 0000)
    cvegeo: str  # entidad (2) o municipio (5)
    valores: dict[str, Decimal]


def _porcentaje(parte: int, total: int) -> Decimal:
    return (Decimal(100) * parte / total).quantize(_CENTESIMA, rounding=ROUND_HALF_UP)


def urbana_y_rural(
    renglones: Iterable[RenglonIter], entidades: Iterable[str]
) -> tuple[list[AgregadoAmbito], list[str]]:
    """Agregados de la entidad y de sus municipios, y los avisos (si hay avisos, la lista va vacía)."""
    entidades = {str(e) for e in entidades}
    totales: dict[tuple[str, str], tuple[int, int | None]] = {}
    urbana: dict[tuple[str, str], int] = {}
    for r in renglones:
        if r.entidad not in entidades:
            continue
        if r.localidad == LOC_TOTAL:
            totales[(r.entidad, r.municipio)] = (r.fila, r.pobtot)
        elif r.localidad not in NO_LOCALIDADES and r.pobtot is not None and r.pobtot >= UMBRAL_URBANO:
            for llave in ((r.entidad, r.municipio), (r.entidad, MUN_ENTIDAD)):
                urbana[llave] = urbana.get(llave, 0) + r.pobtot

    avisos: list[str] = []
    for entidad in sorted(entidades):
        estatal = totales.get((entidad, MUN_ENTIDAD))
        municipales = {m: t for (e, m), t in totales.items() if e == entidad and m != MUN_ENTIDAD}
        if estatal is None or estatal[1] is None:
            avisos.append(
                f"urbana y rural: el archivo no trae la población total legible de la entidad {entidad}"
            )
            continue
        sin_total = sorted(m for m, (_, p) in municipales.items() if p is None)
        if sin_total:
            avisos.append(f"urbana y rural: municipios sin población total legible: {', '.join(sin_total)}")
            continue
        suma = sum(p for _, p in municipales.values() if p is not None)
        if suma != estatal[1]:
            avisos.append(
                f"urbana y rural: la suma de los municipios ({suma:,}) no da el total de la entidad "
                f"{entidad} ({estatal[1]:,})"
            )
    if avisos:
        return [], avisos

    agregados: list[AgregadoAmbito] = []
    for (entidad, municipio), (fila, total) in sorted(totales.items()):
        if total is None:  # no ocurre: los avisos de arriba ya lo detuvieron
            continue
        urb = urbana.get((entidad, municipio), 0)
        valores = {"pob_urbana": Decimal(urb), "pob_rural": Decimal(total - urb)}
        if total > 0:
            valores |= {"pct_urbana": _porcentaje(urb, total), "pct_rural": _porcentaje(total - urb, total)}
        cvegeo = entidad if municipio == MUN_ENTIDAD else entidad + municipio
        agregados.append(AgregadoAmbito(fila, cvegeo, valores))
    return agregados, []
