"""Puertos del dominio electoral en oro: marcos electorales, secciones, elecciones y resultados por casilla
(ADR-017, ADR-018, ADR-027)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from veta.ingesta.aplicacion.consultas import SeccionLeida
from veta.territorial.dominio.boleta import Opcion


@dataclass(frozen=True)
class MarcoParaGuardar:
    cve_ent: str
    acuerdo: str
    procesos: str
    vigente_desde: date
    distritos_federales: int | None
    distritos_locales: int | None
    secciones: int
    version_id: int
    vigente_hasta: date | None = None


class RepositorioMarco(Protocol):
    def municipios_existentes(self, claves: set[str]) -> set[str]: ...

    def guardar_marco(self, marco: MarcoParaGuardar) -> int:
        """Crea o actualiza el marco por entidad y acuerdo; devuelve su id."""
        ...

    def guardar_secciones(self, marco_id: int, secciones: Sequence[SeccionLeida]) -> int:
        """Crea o actualiza las secciones del marco por entidad y número; devuelve cuántas guardó."""
        ...


@dataclass(frozen=True)
class SeccionDelMarco:
    id: int
    cvegeo_mun: str
    distrito_local: int | None


@dataclass(frozen=True)
class SeccionNueva:
    """Sección de un marco sin cartografía (2021, por número de sección)."""

    seccion: int
    cvegeo_mun: str
    distrito_local: int | None


@dataclass(frozen=True)
class EleccionParaGuardar:
    cve_ent: str
    cargo: str  # D-22
    anio: int
    fecha_jornada: date
    proceso: str
    marco_id: int
    version_id: int
    tipo_computo: str = "computo"


@dataclass(frozen=True)
class VotoParaGuardar:
    clave_columna: str
    votos: int
    marcas: tuple[str, ...] = ()


@dataclass(frozen=True)
class CasillaParaGuardar:
    fila_origen: int
    seccion_id: int | None
    cvegeo_mun: str | None
    distrito_local: int | None
    tipo: str  # D-24
    numero: int | None
    contigua: int | None
    principio: str
    anulada: bool
    lista_nominal: int | None
    total_votos: int | None
    instalada: bool | None
    estatus_acta: str | None
    marcas: tuple[str, ...] = ()
    votos: tuple[VotoParaGuardar, ...] = ()


class RepositorioElectoral(RepositorioMarco, Protocol):
    def marco_id(self, cve_ent: str, acuerdo: str) -> int | None: ...

    def secciones_del_marco(self, marco_id: int) -> dict[int, SeccionDelMarco]:
        """Número de sección → sección del marco."""
        ...

    def municipios_por_nombre(self, cve_ent: str) -> dict[str, str]:
        """Nombre para ligar (sin acentos ni puntos) → clave del municipio: los nombres del INEGI y las
        equivalencias por nombre vigentes de la entidad."""
        ...

    def guardar_secciones_sin_geometria(
        self, marco_id: int, cve_ent: str, secciones: Sequence[SeccionNueva]
    ) -> dict[int, int]:
        """Crea o actualiza secciones sin geometría; devuelve número de sección → id."""
        ...

    def guardar_correspondencias(self, pares: Sequence[tuple[int, int]], base: str, metodo: str) -> int:
        """Reemplaza la correspondencia de cada sección de origen por las dadas (proporción 1)."""
        ...

    def guardar_eleccion(self, eleccion: EleccionParaGuardar) -> int:
        """Crea o actualiza la elección por entidad, cargo y año; devuelve su id."""
        ...

    def reemplazar_resultados(
        self, eleccion_id: int, opciones: Sequence[Opcion], casillas: Sequence[CasillaParaGuardar]
    ) -> int:
        """Reemplaza las opciones de boleta, las casillas y sus votos de la elección (siembra los partidos
        que falten); devuelve cuántas casillas guardó."""
        ...
