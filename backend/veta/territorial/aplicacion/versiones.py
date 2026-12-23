"""De qué versión de bronce sale cada valor publicado (E6, sesión 3; patrón de ADR-039).

Otros módulos lo usan para escribir el linaje de lo que calculan con esos valores (un hallazgo con evidencia
`indicador_valor`) sin leer las tablas de territorial.
"""

from collections.abc import Sequence
from typing import Protocol


class LectorVersiones(Protocol):
    def de_valores(self, valor_ids: Sequence[int]) -> dict[int, int]: ...


_lector: LectorVersiones | None = None


def configurar(lector: LectorVersiones | None) -> None:
    global _lector
    _lector = lector


def versiones_de_valores(valor_ids: Sequence[int]) -> dict[int, int]:
    """`{indicador_valor_id: version_id}`; los ids que no existen no aparecen."""
    if _lector is None:
        raise RuntimeError("El lector de versiones no está configurado (TerritorialConfig.ready)")
    return _lector.de_valores(sorted(set(valor_ids)))
