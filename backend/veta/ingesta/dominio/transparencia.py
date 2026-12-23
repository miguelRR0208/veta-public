"""Plazos de las solicitudes de transparencia (M-07, IC-07): días hábiles, sin suponer la ley.

Los plazos (días hábiles de respuesta y de prórroga, y con cuánta anticipación se avisa) y los días inhábiles
se configuran en el panel (`bronce.plazo_transparencia` y `bronce.dia_inhabil`). Aquí solo se cuentan:
sábados y domingos nunca son hábiles; los demás días inhábiles los declara el operador.
"""

from collections.abc import Collection
from datetime import date, timedelta

ESTADOS_ABIERTOS = ("enviada", "prorroga")
PLAZO_RESPUESTA = "respuesta"
PLAZO_PRORROGA = "prorroga"
PLAZO_AVISO = "aviso"
PLAZOS = (PLAZO_RESPUESTA, PLAZO_PRORROGA, PLAZO_AVISO)


def es_habil(dia: date, inhabiles: Collection[date]) -> bool:
    return dia.weekday() < 5 and dia not in inhabiles


def sumar_dias_habiles(inicio: date, dias: int, inhabiles: Collection[date]) -> date:
    """El día hábil número `dias` contado a partir del día siguiente a `inicio`."""
    if dias < 0:
        raise ValueError("los días hábiles no pueden ser negativos")
    dia = inicio
    contados = 0
    while contados < dias:
        dia += timedelta(days=1)
        if es_habil(dia, inhabiles):
            contados += 1
    return dia


def dias_habiles_entre(desde: date, hasta: date, inhabiles: Collection[date]) -> int:
    """Días hábiles después de `desde` y hasta `hasta` inclusive (0 si `hasta` no es posterior)."""
    total = 0
    dia = desde
    while dia < hasta:
        dia += timedelta(days=1)
        if es_habil(dia, inhabiles):
            total += 1
    return total


def por_vencer(hoy: date, limite: date, aviso_dias: int, inhabiles: Collection[date]) -> bool:
    """Se avisa cuando faltan `aviso_dias` hábiles o menos, o si ya venció."""
    return dias_habiles_entre(hoy, limite, inhabiles) <= aviso_dias
