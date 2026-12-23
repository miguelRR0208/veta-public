"""Puertos de plata: el procesador de cada conjunto y el repositorio de cargas, validaciones y cuarentena."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from veta.ingesta.dominio.reglas import Incidencia

LlaveConjunto = tuple[str, str]  # (clave de la fuente, nombre del conjunto)


@dataclass(frozen=True)
class FilaPlata:
    """Una fila lista para la tabla de plata del conjunto (columnas ya estandarizadas)."""

    fila_origen: int
    cvegeo: str | None
    valores: Mapping[str, Any]
    tabla: str | None = None  # para paquetes con varias capas; si falta, la del procesador


@dataclass(frozen=True)
class Lote:
    """Lo que el procesador leyó de un archivo: filas, incidencias y el registro original de cada fila
    (para la cuarentena)."""

    filas_leidas: int
    filas: Sequence[FilaPlata]
    incidencias: Sequence[Incidencia]
    originales: Mapping[int, Mapping[str, Any]]
    columnas: tuple[str, ...] | None = None  # E6: para avisar un cambio de formato contra la versión anterior


@dataclass(frozen=True)
class VersionInfo:
    id: int
    conjunto: LlaveConjunto
    conjunto_id: int
    ruta: str
    estado: str
    # E6: lo que hace falta para comparar contra la versión anterior (RT-18).
    version_anterior_id: int | None = None
    fecha_corte: date | None = None
    umbral_cambio_brusco: Decimal | None = None
    base_minima_cambio: Decimal | None = None
    rupturas: tuple[date, ...] = ()


@dataclass(frozen=True)
class CargaGuardada:
    id: int
    estado: str
    filas_leidas: int
    filas_cargadas: int
    filas_detenidas: int
    columnas: tuple[str, ...] | None = None


class ProcesadorConjunto(Protocol):
    """Lee el archivo de un conjunto, aplica sus reglas RT-18 y guarda en su tabla de plata."""

    tabla: str

    def leer(self, ruta: Path) -> Lote: ...

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        """Guarda las filas y devuelve el id de cada una por su fila de origen (para las marcas)."""
        ...


@runtime_checkable
class ProcesadorComparable(Protocol):
    """Procesador cuyos valores se comparan contra la versión anterior (cambio brusco, RT-18)."""

    def comparables(self, filas: Sequence[FilaPlata]) -> Mapping[tuple[str, str], Decimal]:
        """Valores numéricos por (cvegeo, variable)."""
        ...

    def filas_de_carga(self, carga_id: int) -> Sequence[FilaPlata]:
        """Las filas que guardó una carga, para comparar con ellas."""
        ...


@runtime_checkable
class ProcesadorConRevision(Protocol):
    """Procesador cuyo archivo espera una revisión humana antes de pasar a plata (M-05, R7)."""

    def pendiente(self, version_id: int) -> bool:
        """`True` mientras falte revisar algo de la versión (o no se haya extraído todavía)."""
        ...


@runtime_checkable
class ProcesadorCorregible(Protocol):
    """Procesador que vuelve a validar registros sueltos: permite corregir a mano una fila de la cuarentena
    (UI-11, decisión del 6 nov). Los que no lo implementan solo se reprocesan o se descartan."""

    def leer_registros(self, registros: Mapping[int, Mapping[str, str]]) -> Lote:
        """Valida los registros (columna → texto) por su fila de origen, con las mismas reglas que `leer`."""
        ...


class RepositorioPlata(Protocol):
    def leer_version(self, version_id: int) -> VersionInfo: ...

    def carga_existente(
        self, version_id: int, regla_version: str, procesador_version: str = "1"
    ) -> CargaGuardada | None: ...

    def carga_vigente(self, version_id: int) -> CargaGuardada | None:
        """La carga cuyas filas leen las consultas (una por versión; E6, reprocesar una versión)."""
        ...

    def iniciar_carga(
        self,
        version_id: int,
        regla_version: str,
        procesador_version: str = "1",
        columnas: tuple[str, ...] | None = None,
    ) -> int: ...

    def guardar_validaciones(self, carga_id: int, incidencias: Sequence[Incidencia]) -> list[int]:
        """Guarda las incidencias y devuelve sus ids en el mismo orden."""
        ...

    def poner_en_cuarentena(self, validacion_id: int, registro: Mapping[str, Any]) -> None: ...

    def marcar(
        self, carga_id: int, tabla: str, fila_id: int, columna: str | None, tipo: str, detalle: str
    ) -> None: ...

    def cerrar_carga(
        self, carga_id: int, *, estado: str, leidas: int, cargadas: int, detenidas: int
    ) -> CargaGuardada: ...

    def cambiar_estado_version(self, version_id: int, estado: str) -> None: ...
