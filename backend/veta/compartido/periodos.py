"""Periodos por meses hacia atrás (núcleo compartido puro): lo usan la demanda (gira, E11) y las quejas
publicadas de la prioridad (territorial), con la misma regla que la demanda de un municipio (E10)."""

import calendar
from datetime import date


def desde_meses(meses: int, hoy: date) -> date | None:
    """Primer día del periodo: `meses` meses antes de hoy (mismo día; fin de mes si no existe); 0 = todo."""
    if meses < 0:
        raise ValueError("Los meses no pueden ser negativos")
    if meses == 0:
        return None
    anio, mes = divmod(hoy.year * 12 + hoy.month - 1 - meses, 12)
    mes += 1
    return date(anio, mes, min(hoy.day, calendar.monthrange(anio, mes)[1]))
