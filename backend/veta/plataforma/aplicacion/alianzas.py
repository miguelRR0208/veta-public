"""Alianzas vigentes para los cálculos de otros módulos (patrón de ADR-039; E4, decisiones B y C).

Una coalición es un actor de tipo `partido_coalicion` con integrantes (vínculo `integra`, con fechas, D-52).
Se editan en la aplicación, nunca en el código. Aquí se leen en tipos simples: para cada coalición vigente en
una fecha, los actores que la integran. `PlataformaConfig.ready()` conecta la consulta del ORM.
"""

from collections.abc import Callable
from datetime import date

Consulta = Callable[[date], list[tuple[int, int]]]

_consulta: Consulta | None = None


def configurar(consulta: Consulta | None) -> None:
    global _consulta
    _consulta = consulta


def consulta_actual() -> Consulta | None:
    """La consulta conectada (las pruebas la guardan para restaurarla)."""
    return _consulta


def coaliciones_vigentes(fecha: date, *, consulta: Consulta | None = None) -> dict[int, frozenset[int]]:
    """Cada coalición con integrantes vigentes en la fecha (actor de la coalición -> actores que la integran).
    Un vínculo vale desde `desde` (sin fecha: desde siempre) hasta `hasta` (sin fecha: sigue)."""
    elegida = consulta if consulta is not None else _consulta
    if elegida is None:
        raise RuntimeError("Alianzas sin configurar: PlataformaConfig.ready() debe llamar a configurar()")
    integrantes: dict[int, set[int]] = {}
    for coalicion, actor in elegida(fecha):
        integrantes.setdefault(coalicion, set()).add(actor)
    return {coalicion: frozenset(actores) for coalicion, actores in sorted(integrantes.items())}
