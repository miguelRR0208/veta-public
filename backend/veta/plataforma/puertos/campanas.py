"""Puertos de campañas (ADR-012)."""

from collections.abc import Iterable
from typing import Protocol

from veta.plataforma.dominio.campana import Campana, Membresia, ResumenCampana


class RepositorioCampanas(Protocol):
    def reservar_id(self) -> int: ...

    def insertar(self, campana: Campana) -> None:
        """Guarda la campaña. Lanza CampanaNoExclusiva si choca con otra activa de la misma elección."""
        ...

    def agregar_miembro(self, campana_id: int, usuario_id: int, rol: str) -> None: ...

    def membresia(self, usuario_id: int, campana_id: int) -> Membresia | None: ...


class FijarContexto(Protocol):
    def __call__(self, usuario_id: int | None, campanas: Iterable[int]) -> None: ...


class LectorCampanas(Protocol):
    def campanas_de(self, usuario_id: int) -> list[ResumenCampana]:
        """Campañas no borradas en las que el usuario es miembro activo."""
        ...
