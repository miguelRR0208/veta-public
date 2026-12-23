"""Puerto de lectura de «Mi estado» (UI-15; ADR-043): la estructura sembrada y las cifras de la entidad.

Tipos simples, sin Django. Las cifras viajan como `Decimal` exacto.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from veta.territorial.dominio.estado import DefinicionSerie, Punto


@dataclass(frozen=True)
class EntidadLeida:
    cvegeo: str
    nombre: str
    municipios: int


@dataclass(frozen=True)
class TemaLeido:
    """Un tema (sin padre) o un subtema (con padre)."""

    clave: str
    padre: str | None
    titulo: str
    descripcion: str | None
    icono: str
    ambito: str | None  # nombre del ámbito del catálogo; solo en los temas
    titular_indicador: str | None
    titular_etiqueta: str | None
    reserva_indicador: str | None
    reserva_etiqueta: str | None
    # E13, sesión 6: las tarjetas cuyas oraciones principales forman el resumen del tema, en orden.
    resumen: tuple[str, ...] = ()


@dataclass(frozen=True)
class TarjetaLeida:
    clave: str
    subtema: str
    titulo: str
    subtitulo: str
    tipo: str
    eje: str
    color: str
    unidad: str
    ancho: int
    alto: str
    nivel: str
    centro: str | None
    maximo: Decimal | None
    nota: str | None
    motivo_sin_dato: str | None
    # E13, sesión 6: plantilla de su oración (vacía = sin oración), si la lectura se ve en la tarjeta y qué
    # indicador abre «Ver en el mapa» (solo si existe por municipio).
    plantilla: str = ""
    con_lectura: bool = False
    mapa_indicador: str | None = None


@dataclass(frozen=True)
class LecturaVisible:
    """Una oración revisada y vigente (`oro.estado_lectura`); la de un tema no lleva cifra clave."""

    periodo: str
    texto: str
    cifra: Decimal | None = None
    cifra_texto: str | None = None
    etiqueta: str | None = None


@dataclass(frozen=True)
class IndicadorDeEstado:
    clave: str
    unidad: str


class LectorEstado(Protocol):
    def entidad(self, campana_id: int | None) -> EntidadLeida | None:
        """La entidad de la campaña activa; sin campaña, la primera de `VETA_ENTIDADES`."""
        ...

    def temas(self) -> list[TemaLeido]:
        """Temas y subtemas visibles, en su orden."""
        ...

    def tarjetas(self, tema: str | None = None) -> list[TarjetaLeida]:
        """Tarjetas visibles en su orden; con `tema`, solo las de los subtemas de ese tema."""
        ...

    def series(self, tarjetas: Sequence[str]) -> dict[str, list[DefinicionSerie]]:
        """Por tarjeta, sus series en el orden de la semilla."""
        ...

    def puntos(self, cvegeo: str, indicadores: Sequence[str]) -> dict[str, list[Punto]]:
        """Por indicador, todas las cifras del territorio (cada periodo y metodología)."""
        ...

    def con_datos(self, cvegeo: str, indicadores: Sequence[str]) -> set[str]:
        """Los indicadores que tienen al menos un valor no nulo para el territorio."""
        ...

    def unidades(self, indicadores: Sequence[str]) -> dict[str, str]: ...

    def referencias(self, indicadores: Sequence[str]) -> dict[str, dict[str, Decimal | None]]:
        """E13, sesión 5: por indicador y etiqueta de periodo, la cifra nacional
        (`oro.indicador_referencia`); vacío si la fuente no la publica."""
        ...

    def lecturas(self, cvegeo: str) -> dict[tuple[str, str], LecturaVisible]:
        """E13, sesión 6: las oraciones **revisadas y vigentes** de la entidad, por («tema» o «tarjeta»,
        clave). Una oración sin revisar no sale de aquí."""
        ...
