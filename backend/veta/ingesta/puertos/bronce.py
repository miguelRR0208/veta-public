"""Puertos de bronce: dónde se guardan los archivos, cómo se leen sus encabezados y el repositorio."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from veta.ingesta.dominio.ficha import FichaVersion


class FormatoNoAdmitido(ValueError):
    """No hay lector de encabezados para el archivo; sin ver sus columnas no se puede filtrar (RT-13)."""


@dataclass(frozen=True)
class ArchivoGuardado:
    sha256: str
    ruta: str
    bytes: int


@dataclass(frozen=True)
class ConjuntoInfo:
    id: int
    permitido: bool
    campos_permitidos: tuple[str, ...]
    # E13: tablas (miembros de un ZIP u hojas de un XLSX) que el procesador lee. Vacío = todas.
    tablas: tuple[str, ...] = ()


class AlmacenArchivos(Protocol):
    def guardar(self, origen: Path) -> ArchivoGuardado:
        """Copia el archivo a bronce con su huella como nombre. Idempotente: el mismo contenido, un lugar."""
        ...


class LectorEncabezados(Protocol):
    def encabezados(self, ruta: Path, solo: Sequence[str] = ()) -> dict[str, list[str]]:
        """Nombres de columna de cada tabla del archivo (sin leer filas). Lanza FormatoNoAdmitido.

        Con `solo`, únicamente las tablas declaradas (miembros de un ZIP por su nombre, hojas de un XLSX
        por su título); una declarada que no está también lanza FormatoNoAdmitido.
        """
        ...


class RepositorioBronce(Protocol):
    def buscar_conjunto(self, fuente: str, nombre: str) -> ConjuntoInfo | None: ...

    def version_por_huella(self, sha256: str) -> int | None: ...

    def ultima_version(self, conjunto_id: int) -> int | None: ...

    def crear_version(
        self,
        *,
        conjunto_id: int,
        archivo: ArchivoGuardado,
        nombre_original: str,
        ficha: FichaVersion,
        obtenido_por: str,
        version_anterior_id: int | None,
        etag: str | None = None,
        last_modified: datetime | None = None,
    ) -> int: ...


class RepositorioCorreccion(Protocol):
    """Corrección controlada de la ficha de una versión (ADR-041)."""

    def leer_ficha(self, version_id: int) -> FichaVersion: ...

    def guardar_ficha_corregida(self, version_id: int, ficha: FichaVersion) -> None: ...
