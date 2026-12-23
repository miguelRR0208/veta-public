"""Puertos de los mecanismos asistidos (E6, sesión 3): descargas asistidas y solicitudes (M-03, M-07), tablas
de PDF (M-05) y plantillas de captura (M-06)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Protocol

from veta.ingesta.dominio.pdf import TablaExtraida


@dataclass(frozen=True)
class SolicitudAbierta:
    id: int
    folio: str
    dependencia: str
    fecha_limite: date
    avisada_en: date | None


class RepositorioSeguimiento(Protocol):
    def mecanismo_del_conjunto(self, conjunto_id: int) -> str | None: ...

    def cerrar_descarga_asistida(self, conjunto_id: int, version_id: int) -> int | None:
        """Cierra la descarga asistida pendiente del conjunto con la versión; su id, o `None` si no había."""
        ...

    def cerrar_solicitud(self, conjunto_id: int, version_id: int) -> int | None:
        """Cierra la solicitud abierta más antigua del conjunto con la versión de su respuesta."""
        ...

    def solicitudes_abiertas(self) -> list[SolicitudAbierta]: ...

    def marcar_avisada(self, solicitud_id: int, dia: date) -> None: ...

    def plazos(self) -> dict[str, int]: ...

    def dias_inhabiles(self) -> set[date]: ...


@dataclass(frozen=True)
class TablaGuardada:
    id: int
    version_id: int
    pagina: int
    indice: int
    celdas: list[list[str]]
    filas_encabezado: int
    estado: str


class ExtractorPdf(Protocol):
    def extraer(self, ruta: Path) -> list[TablaExtraida]: ...


class RepositorioTablasPdf(Protocol):
    def ruta_si_es_pdf_m05(self, version_id: int) -> str | None:
        """Ruta en bronce de la versión si es un PDF de un conjunto M-05; `None` si no."""
        ...

    def tiene_tablas(self, version_id: int) -> bool: ...

    def guardar_tablas(self, version_id: int, tablas: Sequence[tuple[TablaExtraida, str, str]]) -> None:
        """Guarda (tabla, estado, nota) de cada tabla extraída."""
        ...

    def tabla(self, tabla_id: int) -> TablaGuardada | None: ...

    def decidir(
        self,
        tabla_id: int,
        estado: str,
        usuario_id: int | None,
        momento: datetime,
        filas_encabezado: int,
        nota: str,
    ) -> None: ...

    def tablas(self, version_id: int) -> list[TablaGuardada]: ...
