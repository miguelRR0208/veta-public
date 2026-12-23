"""Reglas puras del outbox (ADR-015): reintentos con espera creciente y mensaje de error guardable."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from veta.compartido.datos_personales import retirar_datos_personales
from veta.compartido.eventos import EventoDominio

MAX_INTENTOS = 5
LARGO_ERROR = 2000
ESPERA_BASE = timedelta(minutes=1)
ESPERA_MAXIMA = timedelta(minutes=60)


@dataclass(frozen=True)
class EventoPendiente:
    id: int
    evento: EventoDominio
    intentos: int


@dataclass(frozen=True)
class ResultadoFallo:
    intentos: int
    agotado: bool
    proximo_intento: datetime | None


def espera_tras_fallo(intentos: int) -> timedelta:
    """Espera creciente: 1, 2, 4, 8… minutos tras el intento n, con tope de una hora."""
    if intentos < 1:
        raise ValueError("La espera se calcula a partir del primer intento")
    if intentos > 8:  # 2**7 minutos ya supera el tope; evita potencias enormes
        return ESPERA_MAXIMA
    espera: timedelta = ESPERA_BASE * (2 ** (intentos - 1))
    return min(espera, ESPERA_MAXIMA)


def registrar_fallo(intentos_previos: int, max_intentos: int, ahora: datetime) -> ResultadoFallo:
    """Tras un fallo: un intento más y su espera; al llegar al máximo, el evento pasa a la cola de errores."""
    if intentos_previos < 0 or max_intentos < 1:
        raise ValueError("Intentos previos no negativos y máximo de al menos 1")
    intentos = intentos_previos + 1
    agotado = intentos >= max_intentos
    proximo = None if agotado else ahora + espera_tras_fallo(intentos)
    return ResultadoFallo(intentos=intentos, agotado=agotado, proximo_intento=proximo)


def mensaje_de_error(error: BaseException, largo: int = LARGO_ERROR) -> str:
    texto = retirar_datos_personales(f"{type(error).__name__}: {error}")
    return texto if len(texto) <= largo else texto[: largo - 1] + "…"
