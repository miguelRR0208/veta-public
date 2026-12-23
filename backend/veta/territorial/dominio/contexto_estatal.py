"""Presentación de una cifra según su alcance territorial (E7, Sesión 1, RF-M1-02, R11, Q10).

Una cifra que solo existe a nivel estatal nunca se presenta como municipal: la ficha la muestra como
«dato estatal». Una cifra municipal que falta no se oculta: se presenta como «sin dato municipal» con su
motivo, que viene de la semilla versionada `backend/catalogos/sin_dato_municipal.csv` (la Sesión 2 la lee
para la ficha). El motivo es obligatorio: sin él, la ausencia sería un hueco escondido.
"""

from dataclasses import dataclass

ALCANCES = ("municipal", "estatal", "sin_dato_municipal")


@dataclass(frozen=True)
class Presentacion:
    """Cómo se muestra una cifra en la ficha: su alcance, su etiqueta y, si falta, su motivo."""

    alcance: str
    etiqueta: str
    motivo: str | None = None


def clasificar(
    *,
    solo_estatal: bool,
    tiene_valor_municipal: bool,
    motivo_sin_dato: str | None = None,
) -> Presentacion:
    """Alcance con el que se presenta un indicador en la ficha de un municipio.

    - `solo_estatal`: el indicador solo existe a nivel estatal (`oro.indicador.solo_estatal`); se muestra
      como dato estatal aunque se esté viendo un municipio (Q10).
    - Sin valor municipal y sin `solo_estatal`: «sin dato municipal» con su motivo (obligatorio).
    """
    if solo_estatal:
        return Presentacion(alcance="estatal", etiqueta="Dato estatal")
    if tiene_valor_municipal:
        return Presentacion(alcance="municipal", etiqueta="Dato municipal")
    motivo = (motivo_sin_dato or "").strip()
    if not motivo:
        raise ValueError("un indicador sin valor municipal necesita su motivo de «sin dato»")
    return Presentacion(alcance="sin_dato_municipal", etiqueta="Sin dato municipal", motivo=motivo)
