"""Planificación de revisiones de fuentes (E6, ADR-006, RT-01, RF-G-11).

Cálculo puro, sin base ni red:

- **Periodo** de cada ritmo (D-02). `por_eleccion` y `por_evento` no tienen periodo: no se revisan solos.
- **Publicación esperada** = fecha de corte del último dato + un periodo + desfase de publicación.
- **Retraso**: la publicación esperada más la tolerancia ya pasó y no llegó nada nuevo (RT-18, aviso).
- **Próxima revisión** = la más temprana entre la última revisión más los días entre revisiones y la
  publicación esperada (si todavía no pasa).
- **Reintentos** con espera creciente (5, 20, 80 minutos) y un tope de intentos (por defecto 4).
- **Detección de cambios** sin descargar: ETag, Last-Modified, `metadata_modified` del catálogo o fecha del
  último dato de la serie. Sin nada comparable se descarga y bronce descarta lo repetido por su huella.

Los números de abajo son valores por defecto: cada conjunto los cambia desde el panel (ADR-024).
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

MESES_POR_RITMO = {
    "mensual": 1,
    "trimestral": 3,
    "semestral": 6,
    "anual": 12,
    "quinquenal": 60,
    "decenal": 120,
}
DIAS_POR_RITMO = {"semanal": 7, "quincenal": 15}

DIAS_REVISION_POR_DEFECTO = {
    "semanal": 1,
    "quincenal": 3,
    "mensual": 7,
    "trimestral": 7,
    "semestral": 14,
    "anual": 30,
    "quinquenal": 30,
    "decenal": 30,
}

# M-01 a M-05 se revisan solos; M-06 (captura), M-07 (transparencia) y M-08 (archivo aportado) nunca.
MECANISMOS_AUTOMATICOS = frozenset({"M-01", "M-02", "M-03", "M-04", "M-05"})

ESPERA_BASE_MINUTOS = 5
FACTOR_ESPERA = 4
MAX_INTENTOS = 4
DESFASE_PUBLICACION_DIAS = 0
TOLERANCIA_RETRASO_DIAS = 7


def es_automatico(mecanismo: str) -> bool:
    return mecanismo in MECANISMOS_AUTOMATICOS


def _sumar_meses(fecha: date, meses: int) -> date:
    total = fecha.month - 1 + meses
    anio, mes = fecha.year + total // 12, total % 12 + 1
    return date(anio, mes, min(fecha.day, monthrange(anio, mes)[1]))


def sumar_periodo(fecha: date, ritmo: str) -> date | None:
    if ritmo in MESES_POR_RITMO:
        return _sumar_meses(fecha, MESES_POR_RITMO[ritmo])
    if ritmo in DIAS_POR_RITMO:
        return fecha + timedelta(days=DIAS_POR_RITMO[ritmo])
    return None


def dias_entre_revisiones(ritmo: str, configurado: int | None) -> int | None:
    if ritmo not in DIAS_REVISION_POR_DEFECTO:
        return None
    return configurado if configurado is not None else DIAS_REVISION_POR_DEFECTO[ritmo]


def publicacion_esperada(ritmo: str, fecha_corte: date | None, desfase_dias: int) -> date | None:
    if fecha_corte is None:
        return None
    siguiente = sumar_periodo(fecha_corte, ritmo)
    return None if siguiente is None else siguiente + timedelta(days=desfase_dias)


def dias_de_retraso(
    hoy: date, ritmo: str, fecha_corte: date | None, desfase_dias: int, tolerancia_dias: int
) -> int | None:
    """Días que la fuente lleva de retraso; `None` si va al día o no se puede saber."""
    esperada = publicacion_esperada(ritmo, fecha_corte, desfase_dias)
    if esperada is None:
        return None
    atraso = (hoy - (esperada + timedelta(days=tolerancia_dias))).days
    return atraso if atraso > 0 else None


def proxima_revision(
    ahora: datetime,
    ritmo: str,
    ultima_revision: datetime | None,
    dias_configurados: int | None,
    esperada: date | None,
) -> datetime | None:
    dias = dias_entre_revisiones(ritmo, dias_configurados)
    if dias is None:
        return None
    if ultima_revision is None:
        return ahora
    siguiente = ultima_revision + timedelta(days=dias)
    if esperada is not None and esperada > ultima_revision.date():
        inicio_esperada = datetime.combine(esperada, time(0), tzinfo=ultima_revision.tzinfo)
        siguiente = min(siguiente, inicio_esperada)
    return siguiente


def espera_reintento(
    intento: int, base_minutos: int = ESPERA_BASE_MINUTOS, factor: int = FACTOR_ESPERA
) -> timedelta:
    """Espera tras el fallo número `intento` (1, 2, 3…): 5, 20, 80 minutos con los valores por defecto."""
    return timedelta(minutes=base_minutos * factor ** (intento - 1))


@dataclass(frozen=True)
class DecisionFallo:
    intentos: int
    agotado: bool
    espera: timedelta | None


def tras_fallo(intentos_previos: int, max_intentos: int) -> DecisionFallo:
    intentos = intentos_previos + 1
    if intentos >= max_intentos:
        return DecisionFallo(intentos, True, None)
    return DecisionFallo(intentos, False, espera_reintento(intentos))


@dataclass(frozen=True)
class Huella:
    """Lo que la fuente dice de su archivo sin bajarlo."""

    etag: str | None = None
    last_modified: datetime | None = None
    metadata_modified: datetime | None = None
    ultimo_dato: date | None = None


@dataclass(frozen=True)
class Cambio:
    hay_cambio: bool
    criterio: str  # etag, last_modified, metadata_modified, ultimo_dato o sin_referencia


def _etag(valor: str) -> str:
    return valor[2:] if valor.startswith("W/") else valor


def detectar_cambio(anterior: Huella | None, nueva: Huella) -> Cambio:
    if anterior is None:
        return Cambio(True, "sin_referencia")
    if anterior.etag and nueva.etag:
        return Cambio(_etag(anterior.etag) != _etag(nueva.etag), "etag")
    if anterior.last_modified and nueva.last_modified:
        return Cambio(nueva.last_modified > anterior.last_modified, "last_modified")
    if anterior.metadata_modified and nueva.metadata_modified:
        return Cambio(nueva.metadata_modified > anterior.metadata_modified, "metadata_modified")
    if anterior.ultimo_dato and nueva.ultimo_dato:
        return Cambio(nueva.ultimo_dato > anterior.ultimo_dato, "ultimo_dato")
    return Cambio(True, "sin_referencia")
