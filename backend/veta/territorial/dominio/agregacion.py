"""Agregación de casilla a sección y a municipio, y participación.

Reglas (Plan, «E3 en curso»):

- El acta de representación proporcional (`principio = rp`) no cuenta en la sección ni en el municipio:
  es una segunda boleta de las especiales de diputaciones, y sumarla contaría dos veces a sus electores.
- Una casilla sin sección (VOTOMEX, voto anticipado, o una sección que no está en el marco) cuenta en el
  municipio, no en la sección. VOTOMEX no tiene municipio: solo cuenta en el estado.
- Una casilla anulada por el tribunal no tiene votos. No suma votos y tampoco cuenta en la participación.
- La participación divide los votos entre la lista nominal de las mismas casillas, sin especiales (sus
  electores no están en la lista de la casilla) y sin casillas que no publican lista nominal.

El reparto de las combinaciones (ADR-017) ya viene hecho casilla por casilla en `reparto`.
"""

from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from fractions import Fraction

from veta.territorial.dominio.reparto import Reparto


@dataclass(frozen=True)
class CasillaContada:
    """Lo que la agregación necesita de una casilla ya leída y repartida."""

    reparto: Reparto
    total_votos: int
    tipo: str
    principio: str = "mr"
    seccion: int | None = None
    municipio: str | None = None
    lista_nominal: int | None = None
    anulada: bool = False
    distrito_local: int | None = None
    marcada: bool = False  # alguna marca de calidad en el acta (se cuenta en la lectura)

    def cuenta(self) -> bool:
        return self.principio == "mr" and not self.anulada


def agrupar[Clave: Hashable](
    casillas: Iterable[CasillaContada], clave: Callable[[CasillaContada], Clave | None]
) -> dict[Clave, Reparto]:
    """Suma los repartos por la clave que da `clave`; las casillas sin clave o que no cuentan se omiten."""
    grupos: dict[Clave, Reparto] = {}
    for casilla in casillas:
        grupo = clave(casilla)
        if grupo is None or not casilla.cuenta():
            continue
        grupos[grupo] = grupos[grupo] + casilla.reparto if grupo in grupos else casilla.reparto
    return grupos


def por_seccion(casillas: Iterable[CasillaContada]) -> dict[int, Reparto]:
    return agrupar(casillas, lambda c: c.seccion)


def por_municipio(casillas: Iterable[CasillaContada]) -> dict[str, Reparto]:
    return agrupar(casillas, lambda c: c.municipio)


def por_distrito(casillas: Iterable[CasillaContada]) -> dict[int, Reparto]:
    """Por distrito local de la elección (incluye voto anticipado, que no tiene sección)."""
    return agrupar(casillas, lambda c: c.distrito_local)


def estatal(casillas: Iterable[CasillaContada]) -> Reparto:
    return agrupar(casillas, lambda c: "estado").get("estado", Reparto())


def _con_lista(casillas: Iterable[CasillaContada]) -> tuple[int, int]:
    """Votos y lista nominal de las casillas que cuentan, sin especiales ni casillas sin lista."""
    votos = 0
    lista = 0
    for casilla in casillas:
        if not casilla.cuenta() or casilla.tipo == "especial" or not casilla.lista_nominal:
            continue
        votos += casilla.total_votos
        lista += casilla.lista_nominal
    return votos, lista


def participacion(casillas: Iterable[CasillaContada]) -> Fraction | None:
    """Votos entre lista nominal de las casillas que cuentan; `None` si no hay lista nominal."""
    votos, lista = _con_lista(casillas)
    return Fraction(votos, lista) if lista else None


def lista_nominal(casillas: Iterable[CasillaContada]) -> int | None:
    """La lista nominal de la elección en el territorio: la suma de la de cada casilla, con las mismas reglas
    que la participación (C-23, 13 nov 2026). Es la de esa jornada, no el corte vigente de la lista."""
    _, lista = _con_lista(casillas)
    return lista or None
