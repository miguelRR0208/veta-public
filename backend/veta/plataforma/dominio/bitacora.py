"""Entrada de la bitácora de negocio (RT-07): quién, cuándo y qué, sin datos personales (R9).

La acción viene del catálogo `dom_accion_bitacora` (la base la valida). El detalle se limpia al crearse.
"""

from dataclasses import dataclass
from typing import Any

from veta.compartido.datos_personales import limpiar_estructura


@dataclass(frozen=True)
class EntradaBitacora:
    accion: str
    objeto_tipo: str | None = None
    objeto_id: int | None = None
    campana_id: int | None = None
    usuario_id: int | None = None
    detalle: dict[str, Any] | None = None
    ip: str | None = None

    def __post_init__(self) -> None:
        if not self.accion.strip():
            raise ValueError("La entrada de bitácora necesita una acción")
        if self.objeto_id is not None and not self.objeto_tipo:
            raise ValueError("objeto_id requiere objeto_tipo")
        object.__setattr__(self, "detalle", limpiar_estructura(self.detalle) if self.detalle else None)
