"""Puertos de operación: outbox, avisos, bitácora y reloj (ADR-012, ADR-015)."""

from datetime import datetime
from typing import Protocol

from veta.compartido.eventos import EventoDominio
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.dominio.outbox import EventoPendiente


class Outbox(Protocol):
    def publicar(self, evento: EventoDominio) -> bool:
        """Guarda el evento en la transacción en curso. Devuelve False si ya existía (misma clave)."""
        ...

    def pendientes(self, limite: int, max_intentos: int, ahora: datetime) -> list[EventoPendiente]:
        """Sin entregar, con intentos disponibles y cuya espera ya venció."""
        ...

    def marcar_entregado(self, id_evento: int, momento: datetime) -> None: ...

    def marcar_fallo(
        self, id_evento: int, intentos: int, error: str, proximo_intento: datetime | None
    ) -> None: ...


class Avisos(Protocol):
    def emitir(
        self,
        tipo: str,
        mensaje: str,
        *,
        campana_id: int | None = None,
        referencia_tipo: str | None = None,
        referencia_id: int | None = None,
    ) -> None: ...


class Bitacora(Protocol):
    def registrar(self, entrada: EntradaBitacora) -> None: ...


class Reloj(Protocol):
    def ahora(self) -> datetime: ...
