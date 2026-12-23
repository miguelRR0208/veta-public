"""Puerto de lectura de territorial: lo que la API del mapa y la ficha lee de oro y de `lectura` (ADR-014).

Tipos simples, sin Django. Las cifras viajan como `Decimal` exacto; las fechas, como `date`.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from veta.territorial.dominio.orden import ConfiguracionAmbito


@dataclass(frozen=True)
class TerritorioResumen:
    cvegeo: str
    nombre: str
    nivel: str
    padre: str | None


@dataclass(frozen=True)
class TerritorioDetalle(TerritorioResumen):
    area_km2: Decimal | None
    cabecera: str | None
    localidades: int | None = None  # del ITER 2020; vacío si no está cargado (nunca cero por omisión)


@dataclass(frozen=True)
class AmbitoLeido:
    clave: str
    nombre: str
    es_contexto: bool


@dataclass(frozen=True)
class IndicadorLeido:
    clave: str
    nombre: str
    definicion: str
    unidad: str
    denominador: str | None
    sentido: str
    ambito: str
    tema: str
    tema_nombre: str
    con_datos: bool


@dataclass(frozen=True)
class CifraLeida:
    """Una fila de `lectura.indicador_territorio`."""

    valor_id: int
    indicador: str
    cvegeo: str
    nivel: str
    periodo: str
    valor: Decimal | None
    cv: Decimal | None
    limite_inferior: Decimal | None
    limite_superior: Decimal | None
    marcas: tuple[str, ...]
    valor_estatal: Decimal | None
    diferencia_estatal: Decimal | None
    valor_anterior: Decimal | None
    periodo_anterior: str | None
    cambio: Decimal | None
    lugar_estatal: int | None
    total_lugares: int | None
    fuente: str | None
    version_id: int
    fecha_corte: date | None
    fecha_publicacion: date | None
    metodologia_version: str
    metodologia_nota: str | None


@dataclass(frozen=True)
class GeometriaLeida:
    cvegeo: str
    nombre: str
    geojson: str


@dataclass(frozen=True)
class IndicadorEnMapa:
    clave: str
    por_defecto: bool


class LectorLectura(Protocol):
    def buscar_territorios(
        self, nombre: str | None, clave: str | None, limite: int
    ) -> list[TerritorioResumen]:
        """Entidades y municipios cuyo nombre normalizado contiene `nombre` o cuya clave empieza así."""
        ...

    def territorio(self, cvegeo: str) -> TerritorioDetalle | None: ...

    def ambitos(self) -> list[AmbitoLeido]:
        """En el orden del catálogo."""
        ...

    def indicadores(self) -> list[IndicadorLeido]:
        """Ordenados por ámbito, tema y clave; `con_datos` dice si tiene algún valor en lectura."""
        ...

    def configuracion_ambitos(self, campana_id: int) -> list[ConfiguracionAmbito]: ...

    def indicadores_mapa(self, campana_id: int) -> list[IndicadorEnMapa]: ...

    def cifras_de_indicador(self, indicador: str, nivel: str) -> list[CifraLeida]:
        """Las del periodo más reciente del indicador en ese nivel."""
        ...

    def cifras_de_territorio(self, cvegeo: str) -> list[CifraLeida]:
        """La más reciente de cada indicador del territorio."""
        ...

    def cifras_historicas_de_territorio(self, cvegeo: str) -> list[CifraLeida]:
        """Todas las cifras del territorio, de cada periodo y metodología (el comparador busca ahí el
        periodo que comparten los territorios). Del más reciente al más antiguo dentro de cada indicador."""
        ...

    def indicadores_con_dato_municipal(self) -> set[str]:
        """Las claves de los indicadores con al menos una cifra municipal (el tablero ofrece solo esos)."""
        ...

    def cifras_historicas_de_indicador(self, indicador: str, nivel: str) -> list[CifraLeida]:
        """Todas las cifras del indicador en ese nivel, de cada periodo y metodología (tablero: evolución de
        los municipios). Por territorio, del periodo más antiguo al más reciente."""
        ...

    def cifra(self, valor_id: int) -> CifraLeida | None: ...

    def geometrias(self, nivel: str, nivel_detalle: int) -> list[GeometriaLeida]:
        """GeoJSON (EPSG:4326) de cada territorio del nivel, ordenados por clave."""
        ...

    def nombres_de_marcas(self) -> dict[str, str]: ...

    def distribuciones(self, cvegeo: str) -> dict[str, list[Decimal]]:
        """Por indicador de la ficha: los valores de los municipios de la misma entidad con el mismo periodo
        y metodología que la cifra del territorio, de menor a mayor y sin vacíos (franja de UI-04)."""
        ...
