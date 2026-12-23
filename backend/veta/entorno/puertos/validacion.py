"""Puerto de la validación de afirmaciones (UI-11, RF-G-05; E10 sesión 5)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ValorPendiente:
    pk: int
    campo: str  # tema | blanco | actor_mencionado
    valor: str
    estado: str  # D-73
    afirmacion_id: str
    afirmacion_vigente: bool


class RepositorioValidacion(Protocol):
    def valor(self, pk: int) -> ValorPendiente | None: ...

    def existe(self, campo: str, clave: str) -> bool:
        """¿Hay un tema, blanco o actor con esa clave en el catálogo?"""
        ...

    def crear_tema(self, clave: str, descripcion: str, ambito: str | None) -> None: ...

    def crear_blanco(self, clave: str, tipo: str, descripcion: str) -> None: ...

    def asignar(self, afirmacion_id: str, campo: str, clave: str) -> None:
        """Tema: reemplaza «por clasificar». Blanco y actor mencionado: agrega la liga (sin repetir)."""
        ...

    def resolver(self, pk: int, estado: str, usuario_id: int | None) -> None: ...

    def de_veta(self, afirmacion_ids: Sequence[str]) -> list[str]:
        """Las afirmaciones vigentes capturadas en VETA (las del paquete no se cambian aquí)."""
        ...

    def fijar_verificacion(
        self, afirmacion_ids: Sequence[str], estado: str, usuario_id: int | None
    ) -> int: ...
