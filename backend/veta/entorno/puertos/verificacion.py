"""Puertos del verificador de cifras y de su configuración (E8, sesión 2)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from veta.entorno.dominio.captura_encuestas import Casa
from veta.entorno.dominio.cifras import Liga, PeriodoNombrado
from veta.entorno.dominio.semillas_verificacion import (
    SemillaEscenario,
    SemillaLiga,
    SemillaMetrica,
    SemillaPeriodo,
    SemillaPostulacion,
)


class RepositorioConfiguracionVerificacion(Protocol):
    """Crea lo que falta de la configuración; devuelve 1 si creó, 0 si ya existía (nunca sobrescribe)."""

    def asegurar_liga(self, semilla: SemillaLiga) -> int: ...
    def asegurar_periodo(self, semilla: SemillaPeriodo) -> int: ...
    def asegurar_escenario(self, semilla: SemillaEscenario) -> int: ...
    def asegurar_metrica(self, semilla: SemillaMetrica) -> int: ...
    def asegurar_casa(self, casa: Casa) -> int: ...
    def asegurar_postulacion(self, semilla: SemillaPostulacion) -> int:
        """Lanza LookupError si la encuesta o un actor no están (se informa, no se crea)."""
        ...


@dataclass(frozen=True)
class CifraGuardada:
    id: int
    clave: str  # cifra_id
    actor: str
    indicador_texto: str
    valor: Decimal
    valor_maximo: Decimal | None
    periodo_referido: str | None
    fecha_cita: date
    territorio: str | None
    estado: str
    estado_origen: str


@dataclass(frozen=True)
class CotejoAGuardar:
    estado: str
    calculado: bool
    motivo: str | None
    indicador: str | None  # clave del indicador ligado
    indicador_valor: int | None  # cuando el valor oficial es uno solo
    valor_oficial: Decimal | None
    fuente_oficial: str | None
    periodo_inicio: date | None
    periodo_fin: date | None
    rastro: dict[str, Any]


class RepositorioCotejo(Protocol):
    def ligas(self) -> dict[str, Liga]: ...
    def periodos_nombrados(self) -> dict[str, PeriodoNombrado]: ...
    def cifras(self) -> list[CifraGuardada]: ...
    def guardar(self, cifra_id: int, cotejo: CotejoAGuardar) -> bool:
        """Escribe el cotejo; devuelve True si algo cambió (idempotente)."""
        ...
