"""Puerto de las marcas de revisión (E9, sesión 2): privadas de cada campaña (RT-05)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from veta.entorno.dominio.marcas import EntradaMarca


@dataclass(frozen=True)
class MarcaLeida:
    id: int
    tipo: str
    motivo: str
    estado: str
    objeto_tipo: str
    objeto_clave: str
    nota: str
    creado_en: datetime
    revisado_en: datetime | None


class MarcaRepetida(LookupError):
    pass


class RepositorioMarcas(Protocol):
    def catalogos(self) -> tuple[set[str], set[str]]:
        """Tipos y motivos activos."""
        ...

    def existe(self, objeto_tipo: str, clave: str) -> bool: ...

    def marcar(self, campana_id: int, e: EntradaMarca, usuario_id: int | None) -> int:
        """Crea la marca; `MarcaRepetida` si la campaña ya marcó lo mismo con el mismo tipo."""
        ...

    def cambiar_estado(self, campana_id: int, marca_id: int, estado: str, usuario_id: int | None) -> bool:
        """False si la marca no es de la campaña."""
        ...

    def listar(self, campana_id: int) -> list[MarcaLeida]: ...
