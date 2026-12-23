"""Casos de uso de eventos internos (ADR-015): publicar en el outbox y despachar a los suscriptores.

Los módulos registran sus suscriptores en `suscriptores` (registro global) desde su AppConfig.ready().
Entrega «al menos una vez»: si un suscriptor falla, el evento completo se reintenta en la siguiente
corrida que pase su espera (1, 2, 4… minutos), así que todo suscriptor debe ser idempotente (usa la
clave de idempotencia del evento).
"""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass

from veta.compartido.eventos import EventoDominio
from veta.plataforma.dominio.outbox import MAX_INTENTOS, mensaje_de_error, registrar_fallo
from veta.plataforma.puertos.operacion import Avisos, Outbox, Reloj

Suscriptor = Callable[[EventoDominio], None]
Transaccion = Callable[[], AbstractContextManager[None]]


class RegistroSuscriptores:
    def __init__(self) -> None:
        self._por_evento: dict[str, list[tuple[str, Suscriptor]]] = {}

    def registrar(self, evento: str, nombre: str, funcion: Suscriptor) -> None:
        lista = self._por_evento.setdefault(evento, [])
        if any(n == nombre for n, _ in lista):
            raise ValueError(f"El suscriptor {nombre} ya está registrado para {evento}")
        lista.append((nombre, funcion))

    def suscriptores(self, evento: str) -> list[tuple[str, Suscriptor]]:
        return list(self._por_evento.get(evento, []))


suscriptores = RegistroSuscriptores()


@dataclass(frozen=True)
class ResumenDespacho:
    entregados: int
    fallidos: int
    agotados: int


def publicar_evento(outbox: Outbox, evento: EventoDominio) -> bool:
    return outbox.publicar(evento)


def despachar_pendientes(
    outbox: Outbox,
    registro: RegistroSuscriptores,
    avisos: Avisos,
    reloj: Reloj,
    *,
    limite: int = 100,
    max_intentos: int = MAX_INTENTOS,
    transaccion: Transaccion = nullcontext,
) -> ResumenDespacho:
    entregados = fallidos = agotados = 0
    for pendiente in outbox.pendientes(limite, max_intentos, reloj.ahora()):
        try:
            with transaccion():
                for _, funcion in registro.suscriptores(pendiente.evento.nombre):
                    funcion(pendiente.evento)
                outbox.marcar_entregado(pendiente.id, reloj.ahora())
            entregados += 1
        except Exception as error:
            fallo = registrar_fallo(pendiente.intentos, max_intentos, reloj.ahora())
            mensaje = mensaje_de_error(error)
            with transaccion():
                outbox.marcar_fallo(pendiente.id, fallo.intentos, mensaje, fallo.proximo_intento)
                if fallo.agotado:
                    avisos.emitir(
                        "tarea_fallida",
                        f"El evento {pendiente.evento.nombre} agotó sus {max_intentos} intentos: {mensaje}",
                        referencia_tipo="outbox",
                        referencia_id=pendiente.id,
                    )
            fallidos += 1
            agotados += int(fallo.agotado)
    return ResumenDespacho(entregados, fallidos, agotados)
