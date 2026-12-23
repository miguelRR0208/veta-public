"""Puerto de los registros legislativos (IC-11, E10 sesión 5)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from veta.entorno.puertos.transcripcion import DocumentoNuevo


@dataclass
class ConteoTrayectoria:
    nuevas: int = 0
    actualizadas: int = 0
    sin_cambio: int = 0
    # Ya estaban por el paquete del prototipo: no se tocan (ni el paquete toca lo de VETA).
    del_paquete: int = 0
    ids_nuevos: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PiezaLegislativa:
    registro_id: str
    actor: str
    tipo: str
    descripcion: str
    fecha: str
    autoria: str | None
    fuente_oficial_url: str
    de_veta: bool  # la dio de alta una corrida de VETA (no el paquete)


class RepositorioRegistros(Protocol):
    def guardar_trayectoria(
        self, filas: Sequence[Mapping[str, object]], version_id: int
    ) -> ConteoTrayectoria:
        """Crea lo nuevo; actualiza (con su cambio en `oro.discurso_cambio`) lo que dio de alta una corrida
        anterior de VETA; deja como está lo que trajo el paquete."""
        ...

    def pieza(self, registro_id: str) -> PiezaLegislativa | None: ...

    def documento_existe(self, doc_id: str) -> bool: ...

    def fijar_autoria(self, registro_id: str, autoria: str, version_id: int) -> bool:
        """Solo en registros de VETA y sin autoría de adhesión; devuelve si cambió."""
        ...

    def registrar_documento(self, d: DocumentoNuevo) -> None: ...
