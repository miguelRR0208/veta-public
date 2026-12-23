"""Reparto del voto de las combinaciones de coalición entre sus partidos (ADR-017).

Regla por omisión, `proporcional`: el voto de una combinación se reparte entre sus partidos en proporción
al voto propio de cada uno en la misma casilla. Si ninguno tiene voto propio en esa casilla, se reparte en
partes iguales. La regla `iguales` siempre reparte en partes iguales (parámetro por campaña).

Las cuentas son exactas (`Fraction`): no se redondea hasta mostrar, y la suma de lo repartido es siempre
igual al voto de la casilla. El reparto se hace casilla por casilla; agregar primero y repartir después da
otro resultado, porque el peso de cada partido cambia de una casilla a otra.

El voto de candidaturas independientes, no registradas y nulos no se reparte: queda en `otros`, por
columna del acta.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction

from veta.territorial.dominio.boleta import Opcion

REGLAS = frozenset({"proporcional", "iguales"})


class RepartoInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Reparto:
    """Votos de una casilla (o de una suma de casillas) después de repartir las combinaciones."""

    por_partido: Mapping[str, Fraction] = field(default_factory=dict)
    otros: Mapping[str, int] = field(default_factory=dict)

    def total(self) -> Fraction:
        return sum(self.por_partido.values(), Fraction(0)) + sum(self.otros.values())

    def __add__(self, otro: "Reparto") -> "Reparto":
        return Reparto(_sumar(self.por_partido, otro.por_partido), _sumar(self.otros, otro.otros))


def _sumar[V: (int, Fraction)](a: Mapping[str, V], b: Mapping[str, V]) -> dict[str, V]:
    suma = dict(a)
    for clave, valor in b.items():
        suma[clave] = suma[clave] + valor if clave in suma else valor
    return suma


def repartir(votos: Iterable[tuple[Opcion, int]], regla: str = "proporcional") -> Reparto:
    """Reparte el voto de una casilla. `votos` trae solo las opciones que compitieron en la casilla
    (una celda vacía del acta no es cero: la opción no se incluye)."""
    if regla not in REGLAS:
        raise RepartoInvalido(f"La regla «{regla}» no es una de {sorted(REGLAS)}")
    pares = list(votos)
    for opcion, cantidad in pares:
        if cantidad < 0:
            raise RepartoInvalido(f"«{opcion.clave_columna}» tiene votos negativos")
    propios = {o.partidos[0]: v for o, v in pares if o.tipo == "partido"}
    por_partido: dict[str, Fraction] = {}
    otros: dict[str, int] = {}
    for opcion, cantidad in pares:
        if not opcion.partidos:
            otros[opcion.clave_columna] = otros.get(opcion.clave_columna, 0) + cantidad
            continue
        for partido, parte in _partes(opcion.partidos, propios, regla).items():
            por_partido[partido] = por_partido.get(partido, Fraction(0)) + cantidad * parte
    return Reparto(por_partido, otros)


def _partes(partidos: tuple[str, ...], propios: Mapping[str, int], regla: str) -> dict[str, Fraction]:
    """Fracción que le toca a cada partido de una opción; suman 1."""
    base = sum(propios.get(p, 0) for p in partidos)
    if regla == "iguales" or base == 0:
        return {p: Fraction(1, len(partidos)) for p in partidos}
    return {p: Fraction(propios.get(p, 0), base) for p in partidos}
