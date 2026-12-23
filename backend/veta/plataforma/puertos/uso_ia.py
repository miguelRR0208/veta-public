"""Puerto del registro de usos de IA (`operacion.uso_ia`, RT-12)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class UsoIA:
    proceso: str  # quién lo pidió, p. ej. «entorno.propuestas_encuesta»
    modelo: str
    entrada_ref: str  # qué se le dio (referencia, no el contenido)
    salida_ref: str  # qué devolvió (resumen o referencia)
    usuario_id: int | None


class UsosIA(Protocol):
    def registrar(self, uso: UsoIA) -> int: ...
    def decidir(self, uso_id: int, decision: str, usuario_id: int | None) -> bool:
        """Anota la decisión de la persona; False si el uso no existe."""
        ...
