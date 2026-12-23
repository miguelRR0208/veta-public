"""Vigilancia de los hallazgos sin regla (decisión del usuario del 8 dic 2026; RF-G-10, R7). Puro.

Un hallazgo de regla se vuelve a revisar solo: cada corrida lo confirma, lo reemplaza o lo deja sin sustento.
Uno escrito por una persona o traído por el paquete no tiene regla detrás; desde que la bandeja ordena por
antigüedad en lugar de caducar por fecha, podría quedarse vigente aunque la realidad lo desmienta. Por eso:

- **Información nueva:** llegó una afirmación de alguno de sus actores sobre alguno de sus temas después de
  que se creó o de la última vez que una persona lo revisó. Hacen falta actor **y** tema: sin tema,
  cualquier cosa que dijera el actor lo marcaría.
- **Evidencia retirada:** alguna pieza de su evidencia dejó de estar vigente (el paquete la retiró).

La marca no cambia el hallazgo (R7): lo señala para que una persona lo abra, vea lo nuevo junto a lo que
decía y decida. Mientras tenga la marca no se exporta. Revisarlo otra vez la quita. Una marca ya puesta no
se repite; la de evidencia retirada pesa más que la de información nueva.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

INFORMACION_NUEVA, EVIDENCIA_RETIRADA = "informacion_nueva", "evidencia_retirada"
ATENCIONES = (INFORMACION_NUEVA, EVIDENCIA_RETIRADA)
# Tope de referencias que se guardan con la marca (la pantalla enlaza a ellas; el resto se cuenta).
MAXIMO_DETALLE = 20


@dataclass(frozen=True)
class Referencia:
    tipo: str  # D-48: afirmacion, cifra_citada, propuesta…
    referencia_id: int
    clave: str


@dataclass(frozen=True)
class Vigilado:
    """Un hallazgo vigente sin regla, no descartado."""

    id: int
    creado_en: datetime
    revisado_en: datetime | None
    atencion: str | None
    actores: tuple[int, ...]
    temas: tuple[int, ...]

    @property
    def desde(self) -> datetime:
        """Lo que llegue después de esto es nuevo para quien lo escribió o lo revisó."""
        return max(self.creado_en, self.revisado_en) if self.revisado_en else self.creado_en

    @property
    def vigilable_por_tema(self) -> bool:
        return bool(self.actores) and bool(self.temas)


@dataclass(frozen=True)
class Marca:
    hallazgo_id: int
    atencion: str
    detalle: tuple[Referencia, ...]
    total: int  # cuántas referencias hubo (el detalle guarda hasta MAXIMO_DETALLE)


def decidir(h: Vigilado, *, nuevas: Sequence[Referencia], retiradas: Sequence[Referencia]) -> Marca | None:
    """Qué marca le toca, o None si no cambia nada."""
    if h.atencion == EVIDENCIA_RETIRADA:
        return None
    if retiradas:
        return Marca(h.id, EVIDENCIA_RETIRADA, tuple(retiradas[:MAXIMO_DETALLE]), len(retiradas))
    if h.atencion == INFORMACION_NUEVA or not nuevas or not h.vigilable_por_tema:
        return None
    return Marca(h.id, INFORMACION_NUEVA, tuple(nuevas[:MAXIMO_DETALLE]), len(nuevas))
