"""Cuándo toca la recolección programada de una campaña y qué rango cubre (E10, sesión 3). Código puro."""

from datetime import date, datetime, time, timedelta

MAX_DIAS_CORRIDA = 366  # una corrida a mano cubre a lo más un año (panel y SPA)


def ultimo_momento(dia_semana: int, hora: time, ahora: datetime) -> datetime:
    """El último momento programado (día de la semana y hora, en la zona de `ahora`) que ya pasó."""
    base = datetime.combine(ahora.date(), hora, tzinfo=ahora.tzinfo)
    momento = base - timedelta(days=(ahora.weekday() - dia_semana) % 7)
    return momento if momento <= ahora else momento - timedelta(days=7)


def toca(dia_semana: int, hora: time, ultima: datetime | None, ahora: datetime) -> bool:
    """Toca si nunca ha corrido o si la última corrida fue antes del último momento programado."""
    return ultima is None or ultima < ultimo_momento(dia_semana, hora, ahora)


def rango(
    ultima_hasta: date | None,
    traslape_dias: int,
    hoy: date,
    dias_primera: int,
    hasta_global: date | None = None,
) -> tuple[date, date] | None:
    """[desde, hasta) de la corrida. `hasta` incluye hoy. Empieza donde terminó la última corrida de la
    campaña (o, si es más reciente, la última de cualquier campaña: las búsquedas son públicas y no se
    repiten), menos el traslape; la primera vez cubre `dias_primera` días. `None` si no hay nada que
    buscar."""
    hasta = hoy + timedelta(days=1)
    referencias = [x for x in (ultima_hasta, hasta_global) if x is not None]
    desde = (
        max(referencias) - timedelta(days=traslape_dias)
        if referencias
        else hasta - timedelta(days=dias_primera)
    )
    if referencias and max(referencias) >= hasta:
        return None
    return (desde, hasta) if desde < hasta else None


def corrida_valida(consultas: int, errores: int) -> bool:
    """C-34 (15 nov 2026): una corrida cubre su rango solo si hizo al menos una consulta y no fallaron todas.
    Si no, su rango no se da por buscado: la siguiente corrida empieza donde terminó la última válida."""
    return consultas > 0 and errores < consultas


def proxima(dia_semana: int, hora: time, ultima: datetime | None, ahora: datetime) -> datetime:
    """C-36: cuándo corre la próxima recolección programada. Si ya toca (nunca corrió o se perdió la última),
    corre en la siguiente revisión horaria: se devuelve `ahora`."""
    if toca(dia_semana, hora, ultima, ahora):
        return ahora
    return ultimo_momento(dia_semana, hora, ahora) + timedelta(days=7)


def rango_sugerido(
    ultima_hasta: date | None, traslape_dias: int, hoy: date, dias_primera: int
) -> tuple[date, date]:
    """C-36: el rango que la SPA propone para buscar a mano: desde donde terminó la última corrida válida
    (menos el traslape) hasta hoy incluido. Si ya está cubierto hasta hoy, la última semana."""
    tramo = rango(ultima_hasta, traslape_dias, hoy, dias_primera)
    if tramo is None:
        return hoy - timedelta(days=dias_primera - 1), hoy + timedelta(days=1)
    return tramo


def validar_rango_manual(desde: date, hasta: date) -> list[str]:
    """C-36: las mismas reglas del formulario del panel. `hasta` no se incluye."""
    if desde >= hasta:
        return ["«Desde» debe ser anterior a «hasta»"]
    if (hasta - desde).days > MAX_DIAS_CORRIDA:
        return [f"Una corrida cubre a lo más {MAX_DIAS_CORRIDA} días"]
    return []
