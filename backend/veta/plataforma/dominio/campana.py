"""Campaña: la unidad del sistema (RF-G-01). Reglas puras, sin Django.

Exclusividad por elección (decisión del 2 nov 2026): una persona puede tener precampaña y campaña de la
misma elección, pero no activas a la vez; en general, nunca hay dos campañas activas para el mismo cargo,
entidad, demarcación y año. La base lo garantiza con una restricción única parcial; `choca_con` expresa
la misma regla para el dominio y las pruebas.
"""

from dataclasses import dataclass, field
from datetime import date

CARGOS_ESTATALES = frozenset({"gubernatura", "senaduria", "presidencia"})
CARGOS_CON_DEMARCACION = frozenset({"ayuntamiento", "diputacion_local", "diputacion_federal"})
ETAPAS = frozenset({"precampana", "campana"})
ESTADOS = frozenset({"activa", "cerrada", "borrada"})


class CampanaInvalida(ValueError):
    pass


class CampanaNoExclusiva(Exception):
    """Ya existe otra campaña activa para la misma elección."""

    def __init__(self, eleccion: "Eleccion") -> None:
        self.eleccion = eleccion
        demarcacion = f", demarcación {eleccion.demarcacion}" if eleccion.demarcacion else ""
        super().__init__(
            f"Ya existe otra campaña activa para esa elección ({eleccion.cargo}, entidad {eleccion.cve_ent}"
            f"{demarcacion}, {eleccion.anio}). Cierra la anterior antes de activar otra."
        )


class SinAccesoACampana(PermissionError):
    pass


@dataclass(frozen=True)
class Eleccion:
    cargo: str
    cve_ent: str
    anio: int
    demarcacion: str | None = None

    def __post_init__(self) -> None:
        if self.cargo not in CARGOS_ESTATALES | CARGOS_CON_DEMARCACION:
            raise CampanaInvalida(f"cargo desconocido: {self.cargo!r}")
        if not (len(self.cve_ent) == 2 and self.cve_ent.isdigit() and 1 <= int(self.cve_ent) <= 32):
            raise CampanaInvalida(f"La entidad debe ser una clave de 01 a 32: {self.cve_ent!r}")
        if not 1000 <= self.anio <= 9999:
            raise CampanaInvalida(f"El año de la elección debe tener cuatro cifras: {self.anio}")
        if self.cargo in CARGOS_CON_DEMARCACION and not self.demarcacion:
            raise CampanaInvalida(f"El cargo {self.cargo} necesita demarcación (municipio o distrito)")
        if self.cargo in CARGOS_ESTATALES and self.demarcacion:
            raise CampanaInvalida(f"El cargo {self.cargo} es estatal: no lleva demarcación")


@dataclass(frozen=True)
class Campana:
    id: int | None
    nombre: str
    eleccion: Eleccion
    etapa: str
    estado: str = "activa"
    candidato_actor_id: int | None = None
    partido_actor_id: int | None = None
    inicio_contrato: date | None = None
    fin_contrato: date | None = None
    plazo_retencion_dias: int | None = field(default=None)

    def __post_init__(self) -> None:
        nombre = self.nombre.strip()
        if not nombre:
            raise CampanaInvalida("La campaña necesita un nombre")
        object.__setattr__(self, "nombre", nombre)
        if self.etapa not in ETAPAS:
            raise CampanaInvalida(f"etapa desconocida: {self.etapa!r}")
        if self.estado not in ESTADOS:
            raise CampanaInvalida(f"estado desconocido: {self.estado!r}")
        if self.inicio_contrato and self.fin_contrato and self.fin_contrato < self.inicio_contrato:
            raise CampanaInvalida("El fin del contrato no puede ser anterior a su inicio")
        if self.plazo_retencion_dias is not None and self.plazo_retencion_dias < 0:
            raise CampanaInvalida("El plazo de retención no puede ser negativo")

    def choca_con(self, otra: "Campana") -> bool:
        return (
            self.id != otra.id
            and self.estado == "activa"
            and otra.estado == "activa"
            and self.eleccion == otra.eleccion
        )


@dataclass(frozen=True)
class Membresia:
    campana_id: int
    usuario_id: int
    rol: str
    activo: bool
    estado: str  # estado de la campaña


def puede_activar(membresia: Membresia | None) -> bool:
    """Se puede elegir como activa una campaña de la que se es miembro activo y que no fue borrada."""
    return membresia is not None and membresia.activo and membresia.estado != "borrada"


@dataclass(frozen=True)
class ResumenCampana:
    """Lo que el operador ve de cada campaña suya al elegir la activa (sin datos privados)."""

    id: int
    nombre: str
    cargo: str
    cve_ent: str
    anio: int
    etapa: str
    estado: str
    candidato: str | None = None  # clave del actor candidato (UI-08 lo muestra por omisión)
