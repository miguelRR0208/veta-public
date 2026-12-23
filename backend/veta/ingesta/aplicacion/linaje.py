"""Servicio de linaje para todos los módulos (E6, sesión 3; RT-02, RT-16; patrón de ADR-039).

`operacion.linaje` es de ingesta, pero cada módulo escribe el linaje de lo que **calcula** (6 nov:
lo publicado en oro se rastrea por su propia `version_id`): un dato citable, un hallazgo, una exportación…
dependen de ciertas versiones de bronce. Con eso `retirar_fuente` sabe qué se rompe y cada módulo sabe qué
borrar.

- `registrar_linaje(destino_tipo, destino_id, version_ids)`: reemplaza el linaje de ese destino.
- `quitar_linaje(destino_tipo, destino_ids)`: al borrar el destino.
- `destinos_de_versiones(version_ids, destino_tipo)`: lo que depende de esas versiones.
- `solicitar_llenado()`: publica `ingesta.linaje_solicitado`; cada módulo llena hacia atrás lo suyo
  (idempotente: reemplaza).
"""

from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Protocol

from veta.compartido.eventos import EventoDominio
from veta.plataforma.aplicacion import operacion as servicios

EVENTO_LINAJE_SOLICITADO = "ingesta.linaje_solicitado"
ORIGEN_VERSION = "version"


class RepositorioLinaje(Protocol):
    def reemplazar(self, destino_tipo: str, destino_id: int, origenes: Sequence[tuple[str, int]]) -> None: ...

    def quitar(self, destino_tipo: str, destino_ids: Sequence[int]) -> int: ...

    def destinos(
        self, origen_tipo: str, origen_ids: Sequence[int], destino_tipo: str | None = None
    ) -> dict[str, list[int]]: ...

    def origenes(self, destino_tipo: str, destino_id: int, origen_tipo: str) -> list[int]: ...


_repo: RepositorioLinaje | None = None


def configurar(repo: RepositorioLinaje | None) -> None:
    global _repo
    _repo = repo


def _actual() -> RepositorioLinaje:
    if _repo is None:
        raise RuntimeError("El servicio de linaje no está configurado (IngestaConfig.ready)")
    return _repo


def registrar_linaje(destino_tipo: str, destino_id: int, version_ids: Iterable[int]) -> None:
    origenes = [(ORIGEN_VERSION, int(v)) for v in sorted(set(version_ids))]
    _actual().reemplazar(destino_tipo, destino_id, origenes)


def quitar_linaje(destino_tipo: str, destino_ids: Iterable[int]) -> int:
    return _actual().quitar(destino_tipo, sorted(set(destino_ids)))


def destinos_de_versiones(
    version_ids: Iterable[int], destino_tipo: str | None = None
) -> dict[str, list[int]]:
    return _actual().destinos(ORIGEN_VERSION, sorted(set(version_ids)), destino_tipo)


def versiones_de(destino_tipo: str, destino_id: int) -> list[int]:
    """Las versiones de bronce de las que depende un dato calculado (enlace de vuelta en el panel, UI-11)."""
    return _actual().origenes(destino_tipo, destino_id, ORIGEN_VERSION)


def solicitar_llenado(momento: datetime) -> bool:
    """Pide a cada módulo llenar hacia atrás su linaje (una vez por momento)."""
    return servicios.publicar(
        EventoDominio(
            EVENTO_LINAJE_SOLICITADO, {"solicitado_en": momento.isoformat()}, f"linaje:{momento.isoformat()}"
        )
    )
