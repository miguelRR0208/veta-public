"""Planilla ganadora de cada territorio a partir de las columnas de la boleta (C-23, 13 nov 2026).

El reparto de las combinaciones (ADR-017) sirve para la fuerza de cada partido, pero no dice quién ganó: en
una coalición, la planilla suma los votos de todos sus partidos y de sus combinaciones. Sin el registro de
coaliciones por municipio, la coalición se reconoce en los propios cómputos: los partidos que comparten votos
en una columna de combinación (p. ej. `PAN_PRI_PRD`) contendieron juntos en ese territorio.

- Una combinación con 0 votos no une partidos (no hay evidencia de que contendieran juntos ahí).
- Las candidaturas independientes son planillas por sí solas; nulos y no registrados no son planillas, pero sí
  cuentan en la votación total (el porcentaje es sobre la votación total, como en el resto de Resultados).
- El partido principal de una planilla es el de más votos en su columna propia; con eso se colorea el mapa.
- Describe el cómputo publicado. No considera resoluciones de tribunales ni cambios posteriores (R11).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction

PARTIDO = "partido"
COMBINACION = "combinacion"
INDEPENDIENTE = "independiente"


@dataclass(frozen=True)
class Columna:
    clave: str  # como viene en la boleta: «PAN», «PAN_PRI_PRD», «CAND_IND_1», «NULOS»
    tipo: str  # partido, combinacion, independiente, nulo, no_registrado
    votos: int


@dataclass(frozen=True)
class Planilla:
    partidos: tuple[str, ...]  # en minúsculas, del de más votos propios al de menos
    votos: int
    independiente: bool = False

    @property
    def principal(self) -> str:
        return self.partidos[0]


@dataclass(frozen=True)
class Ganador:
    planilla: Planilla
    porcentaje: Fraction  # de la votación total del territorio
    votacion_total: int


def _partidos_de(clave: str) -> list[str]:
    return [p.lower() for p in clave.split("_") if p]


def planillas(columnas: Sequence[Columna]) -> list[Planilla]:
    """Las planillas del territorio, de la más votada a la menos."""
    propios = {c.clave.lower(): c.votos for c in columnas if c.tipo == PARTIDO}
    padre = {p: p for p in propios}

    def raiz(p: str) -> str:
        while padre[p] != p:
            padre[p] = padre[padre[p]]
            p = padre[p]
        return p

    for c in columnas:
        if c.tipo != COMBINACION or c.votos <= 0:
            continue
        miembros = [p for p in _partidos_de(c.clave) if p in padre]
        for otro in miembros[1:]:
            padre[raiz(otro)] = raiz(miembros[0])

    grupos: dict[str, list[str]] = {}
    for p in propios:
        grupos.setdefault(raiz(p), []).append(p)
    votos: dict[str, int] = {r: sum(propios[p] for p in miembros) for r, miembros in grupos.items()}
    for c in columnas:
        if c.tipo != COMBINACION or c.votos <= 0:
            continue
        miembros = [p for p in _partidos_de(c.clave) if p in padre]
        if miembros:
            votos[raiz(miembros[0])] += c.votos

    salida = [
        Planilla(tuple(sorted(miembros, key=lambda p: (-propios[p], p))), votos[r])
        for r, miembros in grupos.items()
    ]
    salida += [Planilla((c.clave,), c.votos, True) for c in columnas if c.tipo == INDEPENDIENTE]
    return sorted(salida, key=lambda x: (-x.votos, x.partidos))


def ganador(columnas: Sequence[Columna]) -> Ganador | None:
    """La planilla más votada; None si no hay votos. Un empate se resuelve por orden de claves y se nota en
    los datos porque el porcentaje del primero y el segundo es el mismo."""
    todas = planillas(columnas)
    total = sum(c.votos for c in columnas if c.tipo != COMBINACION) + sum(
        c.votos for c in columnas if c.tipo == COMBINACION
    )
    if not todas or todas[0].votos <= 0 or total <= 0:
        return None
    return Ganador(todas[0], Fraction(todas[0].votos, total), total)


def por_territorio(filas: Iterable[tuple[str, str, str, int]]) -> dict[str, Ganador | None]:
    """Filas (territorio, clave de columna, tipo, votos) → ganador de cada territorio."""
    columnas: dict[str, list[Columna]] = {}
    for territorio, clave, tipo, votos in filas:
        columnas.setdefault(territorio, []).append(Columna(clave, tipo, int(votos)))
    return {t: ganador(c) for t, c in columnas.items()}
