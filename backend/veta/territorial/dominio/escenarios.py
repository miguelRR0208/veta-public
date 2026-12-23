"""Escenarios de alianza (RF-M1-13): qué pasaría si se sumaran ciertos partidos, con supuestos visibles.

- Se parte de los votos de una elección por territorio, con las combinaciones ya repartidas (ADR-017, con la
  regla que diga el escenario): por eso no hace falta exponer las combinaciones de la boleta (decisión H).
- La combinación suma, de cada partido elegido, el porcentaje de su voto que se transfiere (0 a 100; sin
  dato, 100). El voto que no se transfiere no se le suma a nadie: es un supuesto y se muestra.
- Los demás partidos se agrupan como en la segmentación (coaliciones del catálogo vigente, sin los partidos
  de la combinación). Gana si supera al primer rival; empatar no es ganar.
- Hereda la marca «estimado» de sus datos. Siempre se presenta como escenario: no es pronóstico ni encuesta
  (R10, R11).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from veta.territorial.dominio.reparto import REGLAS
from veta.territorial.dominio.segmentacion import agrupar

TRANSFERENCIA_COMPLETA = Fraction(100)


class EscenarioInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Escenario:
    partidos: frozenset[str]
    transferencias: Mapping[str, Fraction] = field(default_factory=dict)
    reparto: str = "proporcional"

    def __post_init__(self) -> None:
        if not self.partidos:
            raise EscenarioInvalido("El escenario necesita al menos un partido")
        sobran = set(self.transferencias) - set(self.partidos)
        if sobran:
            raise EscenarioInvalido(
                f"Transferencias de partidos que no están en el escenario: {sorted(sobran)}"
            )
        for partido, valor in self.transferencias.items():
            if not 0 <= valor <= TRANSFERENCIA_COMPLETA:
                raise EscenarioInvalido(f"La transferencia de «{partido}» va de 0 a 100")
        if self.reparto not in REGLAS:
            raise EscenarioInvalido(f"La regla de reparto «{self.reparto}» no es una de {sorted(REGLAS)}")

    def transferencia(self, partido: str) -> Fraction:
        return self.transferencias.get(partido, TRANSFERENCIA_COMPLETA)


@dataclass(frozen=True)
class ResultadoEscenario:
    votos_combinacion: Fraction
    primer_rival: str | None
    votos_primer_rival: Fraction
    gana: bool
    margen_votos: Fraction
    estimado: bool


def evaluar(
    votos: Mapping[str, Fraction],
    escenario: Escenario,
    coaliciones: Sequence[frozenset[str]],
    *,
    estimado: bool = False,
) -> ResultadoEscenario:
    combinacion = sum(
        (
            votos.get(p, Fraction(0)) * escenario.transferencia(p) / TRANSFERENCIA_COMPLETA
            for p in escenario.partidos
        ),
        Fraction(0),
    )
    _, rivales = agrupar(votos, escenario.partidos, coaliciones)
    primero = max(sorted(rivales), key=lambda k: rivales[k]) if rivales else None
    votos_rival = rivales[primero] if primero is not None else Fraction(0)
    return ResultadoEscenario(
        votos_combinacion=combinacion,
        primer_rival=primero,
        votos_primer_rival=votos_rival,
        gana=combinacion > votos_rival,
        margen_votos=combinacion - votos_rival,
        estimado=estimado,
    )


def marcador(resultados: Iterable[ResultadoEscenario]) -> tuple[int, int]:
    """Territorios donde gana y donde no gana (pierde o empata)."""
    lista = list(resultados)
    gana = sum(1 for r in lista if r.gana)
    return gana, len(lista) - gana
