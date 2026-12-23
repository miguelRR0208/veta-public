"""Puerto de los parámetros de cálculo por campaña (campana.parametros, versionados)."""

from dataclasses import dataclass
from typing import Protocol

from veta.plataforma.dominio.configuracion import Parametros


@dataclass(frozen=True)
class CampanaParaCalculo:
    """Lo que el cálculo electoral necesita saber de la campaña, en tipos simples."""

    id: int
    cve_ent: str
    cargo: str
    partido_actor_id: int | None
    candidato_actor_id: int | None = None
    rivales: tuple[int, ...] = ()  # actores con papel de rival activo en la campaña


class RepositorioParametros(Protocol):
    def vigentes(self, campana_id: int) -> tuple[int, Parametros] | None:
        """La última versión de la campaña (id y valores), o None si nunca se configuró."""
        ...

    def guardar(self, campana_id: int, parametros: Parametros, usuario_id: int | None) -> int:
        """Inserta una versión nueva y devuelve su id. Nunca modifica una versión anterior."""
        ...

    def campana(self, campana_id: int) -> CampanaParaCalculo | None:
        """La campaña, si se ve en el contexto de seguridad actual."""
        ...
