"""Puerto de IC-12, Biblioteca de Anuncios de Meta (ADR-028): preparado, sin conectar.

En la fase 1 los anuncios se capturan a mano (E9, RF-M3-11, con su tabla `oro.anuncio_politico`). Este puerto
deja lista la forma en que entraría la API oficial: solo anuncios públicos de actores del catálogo, sin datos
de quienes los ven ni de quienes comentan (R5, R6).
"""

from dataclasses import dataclass
from datetime import date
from typing import Protocol


class FuenteNoConectada(Exception):
    pass


@dataclass(frozen=True)
class AnuncioEncontrado:
    anuncio_id: str  # id de la Biblioteca de Anuncios
    pagina: str  # página pública que lo pagó
    actor_id: str  # actor del catálogo al que corresponde la búsqueda
    inicio: date | None
    fin: date | None
    texto: str
    url: str
    gasto_min: int | None  # rangos públicos que publica Meta (pesos)
    gasto_max: int | None
    impresiones_min: int | None
    impresiones_max: int | None


class FuenteAnuncios(Protocol):
    def buscar(
        self, actor_id: str, terminos: tuple[str, ...], desde: date, hasta: date
    ) -> list[AnuncioEncontrado]:
        """Anuncios públicos de un actor en el periodo (`FuenteNoConectada` mientras no haya adaptador)."""
        ...
