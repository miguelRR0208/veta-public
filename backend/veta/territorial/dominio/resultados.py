"""Resultado agregado de un territorio (estado, municipio, distrito o sección) a partir de sus casillas.

- **Votos:** la suma de los repartos por casilla (ADR-017), sin RP ni anuladas (reglas de `agregacion`).
- **Porcentajes:** sobre la votación total de las casillas que cuentan (partidos, independientes, no
  registrados y nulos). Exactos (`Fraction`); se redondea al mostrar.
- **Primero y segundo:** entre partidos e independientes (no cuentan nulos ni no registrados); el margen es
  la diferencia de porcentajes. Describe el resultado publicado: no es una predicción (R10, R11).
- **Participación:** la de `agregacion.participacion` (sin especiales ni anuladas, ni casillas sin lista).
- **Lista nominal:** la de esas mismas casillas en esa jornada (C-23), para dar la participación con números.
- **Conteos:** casillas que cuentan, anuladas, actas de RP y casillas con alguna marca de calidad.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from veta.territorial.dominio.agregacion import CasillaContada, lista_nominal, participacion
from veta.territorial.dominio.reparto import Reparto

_INDEPENDIENTE = "CAND_IND_"


@dataclass(frozen=True)
class ResultadoAgregado:
    reparto: Reparto
    total_votos: int
    participacion: Fraction | None
    casillas: int
    anuladas: int
    actas_rp: int
    marcadas: int
    lista_nominal: int | None = None

    def porcentajes(self) -> dict[str, Fraction]:
        total = self.reparto.total()
        if not total:
            return {}
        votos: dict[str, Fraction] = {
            **self.reparto.por_partido,
            **{k: Fraction(v) for k, v in self.reparto.otros.items()},
        }
        return {clave: valor / total for clave, valor in votos.items()}

    def primero_y_segundo(self) -> tuple[str | None, str | None, Fraction | None]:
        porcentajes = self.porcentajes()
        contendientes = sorted(
            (
                (valor, clave)
                for clave, valor in porcentajes.items()
                if clave in self.reparto.por_partido or clave.startswith(_INDEPENDIENTE)
            ),
            reverse=True,
        )
        if not contendientes:
            return None, None, None
        primero = contendientes[0]
        if len(contendientes) == 1:
            return primero[1], None, primero[0]
        segundo = contendientes[1]
        return primero[1], segundo[1], primero[0] - segundo[0]


def agregar(casillas: Sequence[CasillaContada]) -> ResultadoAgregado:
    reparto = Reparto()
    total = 0
    for casilla in casillas:
        if casilla.cuenta():
            reparto = reparto + casilla.reparto
            total += casilla.total_votos
    return ResultadoAgregado(
        reparto=reparto,
        total_votos=total,
        participacion=participacion(casillas),
        casillas=sum(1 for c in casillas if c.cuenta()),
        anuladas=sum(1 for c in casillas if c.anulada),
        actas_rp=sum(1 for c in casillas if c.principio == "rp"),
        marcadas=sum(1 for c in casillas if c.marcada and c.cuenta()),
        lista_nominal=lista_nominal(casillas),
    )
