"""Puertos de lectura de gira (ADR-012, ADR-014): visitas de un municipio y evidencia de un evento.

Tipos de lectura simples, sin Django. Una «visita» es un evento público con municipio: el historial de giras
se reconstruye de fuentes públicas (RF-M2-01), no de una agenda privada. Cuando la fecha es la de la nota o el
video que informa del evento y no la del evento mismo, `fecha_es_publicacion` lo dice (R11).
"""

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class Ubicacion:
    tipo: str
    referencia_id: int
    clave: str


@dataclass(frozen=True)
class ActorEvento:
    clave: str
    nombre: str
    tipo: str


@dataclass(frozen=True)
class VisitaLeida:
    evento_id: str
    actor: ActorEvento
    fecha: date
    fecha_es_publicacion: bool
    tipo: str
    localidad: str | None
    con_quien: tuple[str, ...]
    doc_id: str
    documento_titulo: str | None
    documento_url: str | None
    medio: str | None
    medio_propio: bool
    cvegeo: str | None = None  # va en las visitas de un actor (E9); en las de un municipio ya se sabe
    acompana: bool = False  # el actor aparece como acompañante, no como quien encabeza el evento


@dataclass(frozen=True)
class ActorVisitas:
    actor: ActorEvento
    visitas: int


@dataclass(frozen=True)
class VisitasMunicipio:
    cvegeo: str
    total: int
    con_fecha_del_evento: int
    con_fecha_de_publicacion: int
    primera_fecha: date | None
    ultima_fecha: date | None
    por_actor: tuple[ActorVisitas, ...] = field(default_factory=tuple)
    visitas: tuple[VisitaLeida, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class VisitasActor:
    """Visitas públicas de un actor (E9; giras de los rivales, RF-M3-11): eventos suyos o en los que aparece
    como acompañante, con municipio. Solo lectura."""

    actor: str
    total: int
    municipios: tuple[tuple[str, int], ...]  # (cvegeo, visitas), de más a menos
    con_fecha_de_publicacion: int
    primera_fecha: date | None
    ultima_fecha: date | None
    visitas: tuple[VisitaLeida, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class EventoLeido:
    evento_id: str
    actor: ActorEvento
    fecha: date
    fecha_es_publicacion: bool
    tipo: str
    cvegeo: str | None
    localidad: str | None
    con_quien: tuple[str, ...]
    doc_id: str
    vigente: bool
    notas: str


class LectorGira(Protocol):
    def ubicar(self, ids: Collection[str]) -> list[Ubicacion]:
        """Dónde está cada id de evento vigente."""
        ...

    def evento(self, evento_id: str) -> EventoLeido | None: ...

    def visitas_municipio(self, cvegeo: str) -> VisitasMunicipio: ...

    def visitas_actor(self, actor: str, desde: date | None, hasta: date | None) -> VisitasActor: ...
