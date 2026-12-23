"""Valores oficiales de un indicador para otros módulos (E8, sesión 2; patrón de ADR-039).

El verificador de cifras de `entorno` compara lo que cita un actor contra `oro.indicador_valor` sin leer las
tablas de territorial: pide los valores de un indicador (y territorio) y recibe tipos simples con su
metodología, la marca de ruptura y la fuente con su fecha (lo que la pantalla muestra junto al cotejo).
`TerritorialConfig.ready()` conecta la implementación del ORM.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class ValorPublicado:
    id: int
    indicador: str  # clave de oro.indicador
    indicador_nombre: str
    territorio: str  # cvegeo («32» = estado)
    inicio: date
    fin: date
    etiqueta: str
    valor: Decimal
    metodologia: str
    ruptura: bool  # la metodología abre una ruptura de serie
    fuente: str  # clave de la fuente (F-04…)
    conjunto: str
    fecha_corte: date | None
    fecha_publicacion: date | None


class LectorValoresOficiales(Protocol):
    def valores(self, indicador: str, territorio: str | None) -> list[ValorPublicado]: ...
    def por_ids(self, ids: Iterable[int]) -> list[ValorPublicado]: ...


_lector: LectorValoresOficiales | None = None


def configurar(lector: LectorValoresOficiales | None) -> None:
    global _lector
    _lector = lector


def _configurado() -> LectorValoresOficiales:
    if _lector is None:
        raise RuntimeError("El lector de valores oficiales no está configurado (TerritorialConfig.ready)")
    return _lector


def valores_de(indicador: str, territorio: str | None = None) -> list[ValorPublicado]:
    """Valores de un indicador (de un territorio, si se pide), ordenados por territorio y periodo."""
    return _configurado().valores(indicador, territorio)


def valores_por_id(ids: Iterable[int]) -> list[ValorPublicado]:
    """Los valores con esos ids (los que usó un cotejo), con su fuente y fecha."""
    return _configurado().por_ids(ids)
