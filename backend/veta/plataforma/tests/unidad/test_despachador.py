"""Unidad: despachador del outbox y registro de suscriptores (ADR-015), con puertos falsos.

Criterios de E0: un evento entregado dos veces no repite el trabajo (suscriptor idempotente) y un evento
que falla se reintenta hasta agotar sus intentos, con aviso al operador.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.plataforma.aplicacion.eventos import RegistroSuscriptores, despachar_pendientes, publicar_evento
from veta.plataforma.dominio.outbox import EventoPendiente

AHORA = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


class RelojMovil:
    def __init__(self) -> None:
        self.momento = AHORA

    def ahora(self) -> datetime:
        return self.momento

    def avanzar(self, minutos: float) -> None:
        self.momento += timedelta(minutes=minutos)


RELOJ = RelojMovil()


@pytest.fixture(autouse=True)
def _reiniciar_reloj() -> None:
    RELOJ.momento = AHORA


class OutboxFalso:
    def __init__(self) -> None:
        self.filas: dict[int, dict[str, Any]] = {}

    def publicar(self, evento: EventoDominio) -> bool:
        for fila in self.filas.values():
            if (fila["evento"].nombre, fila["evento"].clave_idempotencia) == (
                evento.nombre,
                evento.clave_idempotencia,
            ):
                return False
        nuevo = len(self.filas) + 1
        self.filas[nuevo] = {
            "evento": evento,
            "intentos": 0,
            "entregado_en": None,
            "error": None,
            "proximo_intento": None,
        }
        return True

    def pendientes(self, limite: int, max_intentos: int, ahora: datetime) -> list[EventoPendiente]:
        return [
            EventoPendiente(i, f["evento"], f["intentos"])
            for i, f in self.filas.items()
            if f["entregado_en"] is None
            and f["intentos"] < max_intentos
            and (f["proximo_intento"] is None or f["proximo_intento"] <= ahora)
        ][:limite]

    def marcar_entregado(self, id_evento: int, momento: datetime) -> None:
        self.filas[id_evento]["entregado_en"] = momento

    def marcar_fallo(
        self, id_evento: int, intentos: int, error: str, proximo_intento: datetime | None
    ) -> None:
        self.filas[id_evento].update(intentos=intentos, error=error, proximo_intento=proximo_intento)


class AvisosFalsos:
    def __init__(self) -> None:
        self.emitidos: list[dict[str, Any]] = []

    def emitir(self, tipo: str, mensaje: str, **kwargs: Any) -> None:
        self.emitidos.append({"tipo": tipo, "mensaje": mensaje, **kwargs})


@pytest.fixture
def piezas() -> tuple[OutboxFalso, RegistroSuscriptores, AvisosFalsos]:
    return OutboxFalso(), RegistroSuscriptores(), AvisosFalsos()


def _evento(clave: str = "k1") -> EventoDominio:
    return EventoDominio("fuente.version_cargada", {"version_id": 1}, clave)


def _despachar(piezas: tuple[OutboxFalso, RegistroSuscriptores, AvisosFalsos], **kw: Any) -> Any:
    outbox, registro, avisos = piezas
    return despachar_pendientes(outbox, registro, avisos, RELOJ, **kw)


# --- Registro de suscriptores


def test_registro_devuelve_los_suscriptores_en_orden_de_alta() -> None:
    r = RegistroSuscriptores()
    r.registrar("a.b", "territorial.consolidar", lambda e: None)
    r.registrar("a.b", "hallazgos.reevaluar", lambda e: None)
    assert [n for n, _ in r.suscriptores("a.b")] == ["territorial.consolidar", "hallazgos.reevaluar"]
    assert r.suscriptores("x.y") == []


def test_registro_rechaza_un_suscriptor_repetido_para_el_mismo_evento() -> None:
    r = RegistroSuscriptores()
    r.registrar("a.b", "uno", lambda e: None)
    with pytest.raises(ValueError, match="uno"):
        r.registrar("a.b", "uno", lambda e: None)


# --- Publicar


def test_publicar_es_idempotente_por_nombre_y_clave(piezas: Any) -> None:
    outbox = piezas[0]
    assert publicar_evento(outbox, _evento("k1")) is True
    assert publicar_evento(outbox, _evento("k1")) is False
    assert publicar_evento(outbox, _evento("k2")) is True
    assert len(outbox.filas) == 2


# --- Despachar


def test_entrega_a_cada_suscriptor_y_marca_entregado(piezas: Any) -> None:
    outbox, registro, _ = piezas
    recibidos: list[str] = []
    registro.registrar("fuente.version_cargada", "s1", lambda e: recibidos.append("s1"))
    registro.registrar("fuente.version_cargada", "s2", lambda e: recibidos.append("s2"))
    publicar_evento(outbox, _evento())

    resumen = _despachar(piezas)

    assert recibidos == ["s1", "s2"]
    assert outbox.filas[1]["entregado_en"] == AHORA
    assert (resumen.entregados, resumen.fallidos, resumen.agotados) == (1, 0, 0)


def test_evento_sin_suscriptores_se_marca_entregado(piezas: Any) -> None:
    publicar_evento(piezas[0], _evento())
    assert _despachar(piezas).entregados == 1


def test_fallo_cuenta_un_intento_guarda_el_error_y_se_reintenta(piezas: Any) -> None:
    outbox, registro, avisos = piezas

    def falla(e: EventoDominio) -> None:
        raise RuntimeError("servidor lento")

    registro.registrar("fuente.version_cargada", "s1", falla)
    publicar_evento(outbox, _evento())

    resumen = _despachar(piezas, max_intentos=3)

    assert outbox.filas[1]["intentos"] == 1
    assert outbox.filas[1]["error"] == "RuntimeError: servidor lento"
    assert outbox.filas[1]["entregado_en"] is None
    assert (resumen.fallidos, resumen.agotados) == (1, 0)
    assert avisos.emitidos == []
    assert outbox.filas[1]["proximo_intento"] == AHORA + timedelta(minutes=1)
    assert outbox.pendientes(10, 3, AHORA) == []  # todavía no toca
    assert len(outbox.pendientes(10, 3, AHORA + timedelta(minutes=1))) == 1


def test_un_evento_fallido_no_se_reintenta_antes_de_su_espera(piezas: Any) -> None:
    outbox, registro, _ = piezas
    llamadas: list[datetime] = []

    def falla(e: EventoDominio) -> None:
        llamadas.append(RELOJ.ahora())
        raise RuntimeError("x")

    registro.registrar("fuente.version_cargada", "s1", falla)
    publicar_evento(outbox, _evento())

    _despachar(piezas)  # intento 1 en AHORA; espera 1 min
    RELOJ.avanzar(0.5)
    _despachar(piezas)  # aún no
    RELOJ.avanzar(0.5)
    _despachar(piezas)  # intento 2 en AHORA+1; espera 2 min
    RELOJ.avanzar(1)
    _despachar(piezas)  # aún no
    RELOJ.avanzar(1)
    _despachar(piezas)  # intento 3 en AHORA+3

    assert llamadas == [AHORA, AHORA + timedelta(minutes=1), AHORA + timedelta(minutes=3)]


def test_al_agotar_los_intentos_sale_de_pendientes_y_avisa(piezas: Any) -> None:
    outbox, registro, avisos = piezas

    def falla(e: EventoDominio) -> None:
        raise RuntimeError("servidor caído")

    registro.registrar("fuente.version_cargada", "s1", falla)
    publicar_evento(outbox, _evento())

    for _ in range(3):
        _despachar(piezas, max_intentos=3)
        RELOJ.avanzar(61)

    assert outbox.filas[1]["intentos"] == 3
    assert outbox.filas[1]["proximo_intento"] is None
    assert outbox.pendientes(10, 3, RELOJ.ahora()) == []
    assert len(avisos.emitidos) == 1
    aviso = avisos.emitidos[0]
    assert aviso["tipo"] == "tarea_fallida"
    assert (aviso["referencia_tipo"], aviso["referencia_id"]) == ("outbox", 1)
    assert "fuente.version_cargada" in aviso["mensaje"]
    assert _despachar(piezas, max_intentos=3).fallidos == 0  # ya no se intenta


def test_un_suscriptor_que_falla_detiene_la_entrega_y_el_idempotente_no_repite_trabajo(piezas: Any) -> None:
    """Si s2 falla, el evento se reintenta completo: s1 debe ser idempotente (ADR-015)."""
    outbox, registro, _ = piezas
    hechos: set[str] = set()
    trabajo_real: list[str] = []

    def s1_idempotente(e: EventoDominio) -> None:
        if e.clave_idempotencia in hechos:
            return
        hechos.add(e.clave_idempotencia)
        trabajo_real.append(e.clave_idempotencia)

    estado = {"falla": True}

    def s2_falla_una_vez(e: EventoDominio) -> None:
        if estado.pop("falla", False):
            raise RuntimeError("una vez")

    registro.registrar("fuente.version_cargada", "s1", s1_idempotente)
    registro.registrar("fuente.version_cargada", "s2", s2_falla_una_vez)
    publicar_evento(outbox, _evento())

    _despachar(piezas)
    RELOJ.avanzar(1)
    _despachar(piezas)

    assert outbox.filas[1]["entregado_en"] == AHORA + timedelta(minutes=1)
    assert trabajo_real == ["k1"]


def test_cada_evento_corre_en_su_propia_transaccion_y_el_fallo_en_otra(piezas: Any) -> None:
    outbox, registro, _ = piezas
    bitacora: list[str] = []

    @contextmanager
    def transaccion() -> Iterator[None]:
        bitacora.append("abre")
        try:
            yield
            bitacora.append("confirma")
        except Exception:
            bitacora.append("revierte")
            raise

    def falla(e: EventoDominio) -> None:
        raise RuntimeError("x")

    registro.registrar("fuente.version_cargada", "s1", falla)
    publicar_evento(outbox, _evento())

    _despachar(piezas, transaccion=transaccion)

    assert bitacora == ["abre", "revierte", "abre", "confirma"]


def test_respeta_el_limite_por_corrida(piezas: Any) -> None:
    for i in range(5):
        publicar_evento(piezas[0], _evento(f"k{i}"))
    assert _despachar(piezas, limite=2).entregados == 2
    assert _despachar(piezas, limite=10).entregados == 3
