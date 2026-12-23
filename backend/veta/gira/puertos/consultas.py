"""Puerto de las consultas estatales de gira (E11): visitas de todo el estado, cobertura contra prioridad y
demanda ciudadana. Tipos simples, sin Django.

`gira` lee la prioridad (`lectura.prioridad_municipio`, de `territorial`), la demanda
(`lectura.demanda_municipio`, `lectura.demanda_senal` y `lectura.percepcion`, de `entorno`) y los
indicadores (`lectura.indicador_territorio`) con SQL de solo lectura, como ya lo hace con el documento de
cada visita (decisión 2 del 12 nov): no importa sus tablas ni su código.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from typing import Protocol

from veta.gira.dominio.cobertura import FilaCobertura
from veta.gira.dominio.demanda import IndicadorDelTema, SenalLeida
from veta.gira.dominio.problemas import PercepcionLeida, SenalDetalle
from veta.gira.puertos.lectura import VisitaLeida


@dataclass(frozen=True)
class ActorDeCampana:
    id: int
    clave: str
    nombre: str
    es_candidato: bool


@dataclass(frozen=True)
class BaseActor:
    """Base de cálculo de la cobertura de un actor (igual en todas sus filas)."""

    periodo_inicio: date
    periodo_fin: date
    documentos: int
    minimo: int
    suficiente: bool


@dataclass(frozen=True)
class PrioridadLeida:
    indice: Fraction | None
    deficit_atencion: Fraction | None


class LectorConsultasGira(Protocol):
    def visitas_estado(
        self, actor: str | None, cvegeo: str | None, desde: date | None, hasta: date | None
    ) -> list[VisitaLeida]:
        """Visitas vigentes con municipio (las del actor: encabeza o acompaña), de la más reciente a la más
        antigua."""
        ...

    def afirmaciones_de_visitas(
        self, evento_ids: Collection[str]
    ) -> dict[str, tuple[frozenset[int], list[tuple[int, str | None]]]]:
        """Por visita: los actores de la visita (encabeza y acompañan) y las afirmaciones vigentes
        `(actor_id, tema)` de su documento."""
        ...

    def cobertura(
        self, campana_id: int, actor_id: int
    ) -> tuple[dict[str, FilaCobertura], BaseActor | None]: ...

    def prioridad(self, campana_id: int) -> dict[str, PrioridadLeida]: ...

    def nombres_municipios(self) -> dict[str, str]: ...

    def senales_demanda(self, desde: date | None) -> list[SenalLeida]: ...

    def nombres_temas(self) -> dict[str, str]: ...

    def senales_detalle(self) -> list[SenalDetalle]:
        """Toda la historia de señales vigentes (`lectura.demanda_senal`), sin notas ni ligas."""
        ...

    def percepciones(self) -> list[PercepcionLeida]:
        """Toda la historia de percepción vigente (`lectura.percepcion`), sin notas ni ligas."""
        ...

    def indicadores_demanda(self, campana_id: int, cve_ent: str) -> list[IndicadorDelTema]:
        """Los indicadores asignados a cada tema por la campaña, con sus valores municipales del periodo más
        reciente."""
        ...
