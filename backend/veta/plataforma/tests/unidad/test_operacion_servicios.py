"""Unidad: servicios de operación que plataforma ofrece a los demás módulos (bitácora, eventos, avisos).

Los módulos no importan los adaptadores de plataforma (reglas de la arquitectura): usan estas funciones
de la capa de aplicación, cuyas implementaciones conecta PlataformaConfig.ready().
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.plataforma.aplicacion import operacion
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.dominio.outbox import EventoPendiente


class OutboxFalso:
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []

    def publicar(self, evento: EventoDominio) -> bool:
        if any(e.clave_idempotencia == evento.clave_idempotencia for e in self.eventos):
            return False
        self.eventos.append(evento)
        return True

    def pendientes(self, limite: int, max_intentos: int, ahora: datetime) -> list[EventoPendiente]:
        return []

    def marcar_entregado(self, id_evento: int, momento: datetime) -> None: ...

    def marcar_fallo(
        self, id_evento: int, intentos: int, error: str, proximo_intento: datetime | None
    ) -> None: ...


class BitacoraFalsa:
    def __init__(self) -> None:
        self.entradas: list[EntradaBitacora] = []

    def registrar(self, entrada: EntradaBitacora) -> None:
        self.entradas.append(entrada)


class AvisosFalsos:
    def __init__(self) -> None:
        self.emitidos: list[tuple[str, str, dict[str, Any]]] = []

    def emitir(self, tipo: str, mensaje: str, **opciones: Any) -> None:
        self.emitidos.append((tipo, mensaje, opciones))


@pytest.fixture
def falsos() -> Iterator[tuple[OutboxFalso, BitacoraFalsa, AvisosFalsos]]:
    anteriores = operacion.servicios_actuales()
    outbox, bitacora, avisos = OutboxFalso(), BitacoraFalsa(), AvisosFalsos()
    operacion.configurar(outbox=outbox, bitacora=bitacora, avisos=avisos)
    yield outbox, bitacora, avisos
    operacion.restaurar(anteriores)


def test_publicar_va_al_outbox_configurado(falsos: tuple[OutboxFalso, BitacoraFalsa, AvisosFalsos]) -> None:
    evento = EventoDominio("fuente.version_cargada", {"version_id": 1}, "sha:1")
    assert operacion.publicar(evento) is True
    assert operacion.publicar(evento) is False
    assert falsos[0].eventos == [evento]


def test_registrar_en_bitacora_arma_la_entrada_y_limpia_el_detalle(
    falsos: tuple[OutboxFalso, BitacoraFalsa, AvisosFalsos],
) -> None:
    operacion.registrar_en_bitacora(
        "alta", objeto_tipo="bronce.version", objeto_id=7, detalle={"nota": "correo prueba@ejemplo.com"}
    )
    (entrada,) = falsos[1].entradas
    assert (entrada.accion, entrada.objeto_tipo, entrada.objeto_id) == ("alta", "bronce.version", 7)
    assert entrada.detalle is not None
    assert "prueba@ejemplo.com" not in str(entrada.detalle)


def test_emitir_aviso_va_a_los_avisos_configurados(
    falsos: tuple[OutboxFalso, BitacoraFalsa, AvisosFalsos],
) -> None:
    operacion.emitir_aviso("archivo_rechazado", "Archivo sin ficha", referencia_tipo="entrada")
    assert falsos[2].emitidos == [
        (
            "archivo_rechazado",
            "Archivo sin ficha",
            {"campana_id": None, "referencia_tipo": "entrada", "referencia_id": None},
        )
    ]


def test_sin_configurar_falla_con_un_mensaje_claro() -> None:
    anteriores = operacion.servicios_actuales()
    operacion.restaurar(None)
    try:
        with pytest.raises(RuntimeError, match="configurar"):
            operacion.publicar(EventoDominio("fuente.version_cargada", {}, "x"))
    finally:
        operacion.restaurar(anteriores)
