"""Evento de dominio común a todos los módulos (ADR-015).

Un evento se publica en el outbox en la misma transacción que el cambio que lo origina. Su carga solo lleva
ids y valores técnicos, nunca datos personales; la clave de idempotencia permite que el suscriptor no repita
trabajo si el evento llega dos veces (entrega «al menos una vez»).
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .datos_personales import contiene_dato_personal

_NOMBRE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")


class EventoInvalido(ValueError):
    pass


@dataclass(frozen=True)
class EventoDominio:
    nombre: str
    carga: Mapping[str, Any] = field(default_factory=dict)
    clave_idempotencia: str = ""

    def __post_init__(self) -> None:
        if not _NOMBRE.match(self.nombre):
            raise EventoInvalido(
                f"El nombre del evento debe ser `zona.accion` en minúsculas: {self.nombre!r}"
            )
        if not self.clave_idempotencia.strip():
            raise EventoInvalido("El evento necesita una clave de idempotencia")
        try:
            texto = json.dumps(dict(self.carga), ensure_ascii=False)
        except TypeError as exc:
            raise EventoInvalido(f"La carga del evento debe ser serializable a JSON: {exc}") from exc
        if contiene_dato_personal(texto):
            raise EventoInvalido("La carga del evento contiene un dato personal (R9): solo ids")
