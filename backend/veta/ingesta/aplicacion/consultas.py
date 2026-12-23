"""Consultas de plata que ingesta ofrece a los demás módulos (mismo patrón que ADR-039).

Un módulo solo usa a ingesta por su capa de aplicación; aquí le da lo que necesita leer de plata con tipos
simples (la geometría como WKB en EPSG:6372). La implementación del ORM la conecta `IngestaConfig.ready()`.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol


@dataclass(frozen=True)
class EntidadLeida:
    cvegeo: str
    nombre: str
    geom_wkb: bytes


@dataclass(frozen=True)
class MunicipioLeido:
    cvegeo: str
    cve_ent: str
    cve_mun: str
    nombre: str
    geom_wkb: bytes


@dataclass(frozen=True)
class LocalidadLeida:
    cvegeo: str
    cvegeo_mun: str
    nombre: str
    punto_wkb: bytes | None
    poblacion: int | None


@dataclass(frozen=True)
class SeccionLeida:
    """Una sección del marco electoral del INE en plata; `tipo_ine` es el código tal cual (por confirmar)."""

    cve_ent: str
    seccion: int
    cvegeo_mun: str
    distrito_federal: int
    distrito_local: int
    tipo_ine: str
    geom_wkb: bytes


@dataclass(frozen=True)
class ActaLeida:
    """Un acta de casilla de los cómputos del IEEZ en plata (2021 o 2024), con sus marcas de calidad por
    columna. `cargo` es el de plata (`gubernatura`, `diputacion`, `ayuntamiento`); `votos` lleva el
    encabezado original como llave y `None` cuando la opción no compitió."""

    fila_origen: int
    proceso: str
    cargo: str
    hoja: str
    fila_hoja: int
    distrito_local: int | None
    municipio_ieez: str
    seccion: int | None
    tipo_casilla: str
    id_casilla: int | None
    ext_contigua: int | None
    principio: str
    anulada: bool
    lista_nominal: int | None
    total_votos: int | None
    estatus_acta: str | None
    instalada: bool | None
    votos: dict[str, int | None]
    marcas: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class ListaNominalLeida:
    """Lista nominal de una sección (DERFE). `seccion` vacía = residentes en el extranjero."""

    cve_ent: str
    seccion: int | None
    total: int
    hombres: int | None
    mujeres: int | None
    no_binario: int | None


@dataclass(frozen=True)
class TerritorioEicLeido:
    """Un territorio de la plata de la EIC 2025: los cinco estimadores de cada variable, como texto exacto,
    y las marcas de calidad de cada variable."""

    cvegeo: str
    nivel: str
    censo_completo: bool
    muestra_insuficiente: bool
    valores: dict[str, dict[str, str | None]]
    marcas: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class LinajeVersion:
    """De dónde sale una versión de bronce (RT-02, RT-16): fuente, licencia, archivo, huella y fechas."""

    fuente_clave: str
    institucion: str
    siglas: str | None
    licencia: str
    atribucion: str | None
    conjunto: str
    nombre_original: str
    sha256: str
    bytes: int
    mecanismo: str
    fecha_publicacion: date | None
    fecha_corte: date | None
    fecha_obtencion: datetime


class LectorTerritorioPlata(Protocol):
    def es_marco_geoestadistico(self, version_id: int) -> bool: ...

    def territorio_del_marco(self, version_id: int) -> tuple[list[EntidadLeida], list[MunicipioLeido]]: ...


class LectorLocalidadesPlata(Protocol):
    def es_iter2020(self, version_id: int) -> bool: ...

    def localidades_del_iter(self, version_id: int) -> list[LocalidadLeida]: ...


class LectorSeccionesPlata(Protocol):
    def es_secciones_ine(self, version_id: int) -> bool: ...

    def secciones_ine(self, version_id: int) -> list[SeccionLeida]: ...


class LectorComputosPlata(Protocol):
    def es_computos_ieez(self, version_id: int) -> bool: ...

    def actas_ieez(self, version_id: int) -> list[ActaLeida]: ...


class LectorListaNominalPlata(Protocol):
    def es_lista_nominal(self, version_id: int) -> bool: ...

    def lista_nominal(self, version_id: int) -> list[ListaNominalLeida]: ...


class LectorCatalogo(Protocol):
    def id_conjunto(self, fuente: str, nombre: str) -> int | None:
        """Id del conjunto de bronce, para ligar un indicador a su fuente (IC-14)."""
        ...


@dataclass(frozen=True)
class FilaTabularLeida:
    """Una fila de `plata.dato_tabular`: una variable de una fila de origen, con su territorio y las marcas de
    calidad de esa variable (E13, sesión 4; como en la EIC, no las de toda la fila)."""

    fila_origen: int
    cvegeo: str
    variable: str
    valor: Decimal | None
    texto: str | None
    dimensiones: dict[str, str]
    marcas: tuple[str, ...] = ()
    # E13, sesión 5: precisión publicada de una estimación de encuesta (`error_estandar`, `cv`,
    # `limite_inferior`, `limite_superior`); vacío en los conteos administrativos.
    estimadores: dict[str, Decimal] = field(default_factory=dict)


class LectorEicPlata(Protocol):
    def es_eic2025(self, version_id: int) -> bool: ...

    def fecha_corte(self, version_id: int) -> date | None: ...

    def conjunto_de_version(self, version_id: int) -> int: ...

    def territorios_eic(self, version_id: int) -> list[TerritorioEicLeido]: ...


class LectorTabularPlata(Protocol):
    """Lo que ingesta ofrece leer de la plata tabular (E7, Sesión 2).

    `filas_tabulares` lee la carga vigente de la versión en `plata.dato_tabular`, sea del
    procesador tabular genérico, del de Banxico o de la capa `00l` del Marco. `ambitos_00l` es la
    lectura corta que usa el llenado del ámbito de las localidades.
    """

    def fecha_corte(self, version_id: int) -> date | None: ...

    def conjunto_de_version(self, version_id: int) -> int: ...

    def filas_tabulares(self, version_id: int) -> list[FilaTabularLeida]: ...

    def ambitos_00l(self, version_id: int) -> list[tuple[str, str]]:
        """(clave de localidad de 9 dígitos, ámbito `urbana`/`rural`) de la capa `00l`."""
        ...

    def es_denue(self, version_id: int) -> bool:
        """La versión es del DENUE: su conjunto se revisa por la API del DENUE."""
        ...

    def configuracion_de_version(self, version_id: int) -> dict[str, Any]:
        """La configuración de revisión del conjunto de la versión (vacía si no tiene)."""
        ...


class LectorLinaje(Protocol):
    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        """Vacío si la versión no existe."""
        ...


class LectorPlata(
    LectorTerritorioPlata,
    LectorLocalidadesPlata,
    LectorEicPlata,
    LectorTabularPlata,
    LectorCatalogo,
    LectorLinaje,
    LectorSeccionesPlata,
    LectorComputosPlata,
    LectorListaNominalPlata,
    Protocol,
):
    """Todo lo que ingesta ofrece leer de su plata."""


_lector: LectorPlata | None = None


def configurar(lector: LectorPlata) -> None:
    global _lector
    _lector = lector


def _actual() -> LectorPlata:
    if _lector is None:
        raise RuntimeError(
            "Consultas de ingesta sin configurar: IngestaConfig.ready() debe llamar a configurar()"
        )
    return _lector


class LectorConfigurado:
    """El lector que conectó ingesta al arrancar; es el que usan los otros módulos por omisión."""

    def es_marco_geoestadistico(self, version_id: int) -> bool:
        return _actual().es_marco_geoestadistico(version_id)

    def territorio_del_marco(self, version_id: int) -> tuple[list[EntidadLeida], list[MunicipioLeido]]:
        return _actual().territorio_del_marco(version_id)

    def es_iter2020(self, version_id: int) -> bool:
        return _actual().es_iter2020(version_id)

    def localidades_del_iter(self, version_id: int) -> list[LocalidadLeida]:
        return _actual().localidades_del_iter(version_id)

    def id_conjunto(self, fuente: str, nombre: str) -> int | None:
        return _actual().id_conjunto(fuente, nombre)

    def es_eic2025(self, version_id: int) -> bool:
        return _actual().es_eic2025(version_id)

    def fecha_corte(self, version_id: int) -> date | None:
        return _actual().fecha_corte(version_id)

    def conjunto_de_version(self, version_id: int) -> int:
        return _actual().conjunto_de_version(version_id)

    def territorios_eic(self, version_id: int) -> list[TerritorioEicLeido]:
        return _actual().territorios_eic(version_id)

    def filas_tabulares(self, version_id: int) -> list[FilaTabularLeida]:
        return _actual().filas_tabulares(version_id)

    def ambitos_00l(self, version_id: int) -> list[tuple[str, str]]:
        return _actual().ambitos_00l(version_id)

    def es_denue(self, version_id: int) -> bool:
        return _actual().es_denue(version_id)

    def configuracion_de_version(self, version_id: int) -> dict[str, Any]:
        return _actual().configuracion_de_version(version_id)

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        return _actual().linaje_de_version(version_id)

    def es_secciones_ine(self, version_id: int) -> bool:
        return _actual().es_secciones_ine(version_id)

    def secciones_ine(self, version_id: int) -> list[SeccionLeida]:
        return _actual().secciones_ine(version_id)

    def es_computos_ieez(self, version_id: int) -> bool:
        return _actual().es_computos_ieez(version_id)

    def actas_ieez(self, version_id: int) -> list[ActaLeida]:
        return _actual().actas_ieez(version_id)

    def es_lista_nominal(self, version_id: int) -> bool:
        return _actual().es_lista_nominal(version_id)

    def lista_nominal(self, version_id: int) -> list[ListaNominalLeida]:
        return _actual().lista_nominal(version_id)
