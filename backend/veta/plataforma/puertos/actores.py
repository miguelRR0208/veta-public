"""Puertos del catálogo de actores (ADR-012)."""

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from veta.plataforma.dominio.actor import Actor, Vinculo


@dataclass(frozen=True)
class ActorGuardado:
    id: int
    actor: Actor


@dataclass(frozen=True)
class VinculoGuardado:
    id: int
    vinculo: Vinculo


@dataclass(frozen=True)
class Papel:
    rol: str
    activo: bool


class RepositorioActores(Protocol):
    def todos(self) -> list[ActorGuardado]: ...

    def por_clave(self, clave: str) -> ActorGuardado | None: ...

    def por_id(self, actor_id: int) -> ActorGuardado | None: ...

    def insertar(self, actor: Actor) -> int: ...

    def actualizar(self, actor_id: int, actor: Actor) -> None: ...

    def campanas_activas_con_candidato(self, actor_id: int) -> list[int]:
        """Campañas activas que lo tienen como candidato y que el usuario puede ver."""
        ...

    def tiene_relaciones(self, actor_id: int) -> bool:
        """¿Tiene vínculos (como actor o como vinculado) o papeles en alguna campaña?"""
        ...

    def vinculos_de(self, actor_id: int) -> list[VinculoGuardado]: ...

    def vinculo(self, vinculo_id: int) -> VinculoGuardado | None: ...

    def insertar_vinculo(self, vinculo: Vinculo) -> int: ...

    def cerrar_vinculo(self, vinculo_id: int, hasta: date) -> None: ...

    def papel_de(self, campana_id: int, actor_id: int) -> Papel | None: ...

    def candidato_de(self, campana_id: int) -> int | None: ...

    def guardar_papel(self, campana_id: int, actor_id: int, rol: str, activo: bool) -> None: ...
