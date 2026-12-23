"""Unidad: reglas puras de operación. Reintentos del outbox, mensaje de error y entrada de bitácora."""

from datetime import UTC, datetime, timedelta

import pytest

from veta.compartido.datos_personales import MARCA
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.dominio.outbox import (
    ESPERA_MAXIMA,
    MAX_INTENTOS,
    espera_tras_fallo,
    mensaje_de_error,
    registrar_fallo,
)

AHORA = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


class TestReintentos:
    def test_primer_fallo_cuenta_uno_no_agota_y_espera_un_minuto(self) -> None:
        r = registrar_fallo(intentos_previos=0, max_intentos=3, ahora=AHORA)
        assert (r.intentos, r.agotado) == (1, False)
        assert r.proximo_intento == AHORA + timedelta(minutes=1)

    def test_el_ultimo_intento_permitido_agota_y_ya_no_programa_otro(self) -> None:
        r = registrar_fallo(intentos_previos=2, max_intentos=3, ahora=AHORA)
        assert (r.intentos, r.agotado, r.proximo_intento) == (3, True, None)

    def test_mas_alla_del_maximo_sigue_agotado(self) -> None:
        assert registrar_fallo(intentos_previos=7, max_intentos=3, ahora=AHORA).agotado

    def test_valores_imposibles(self) -> None:
        with pytest.raises(ValueError):
            registrar_fallo(intentos_previos=-1, max_intentos=3, ahora=AHORA)
        with pytest.raises(ValueError):
            registrar_fallo(intentos_previos=0, max_intentos=0, ahora=AHORA)

    def test_maximo_por_defecto_es_positivo(self) -> None:
        assert MAX_INTENTOS >= 1


class TestEsperaCreciente:
    @pytest.mark.parametrize(("intentos", "minutos"), [(1, 1), (2, 2), (3, 4), (4, 8), (5, 16), (6, 32)])
    def test_se_duplica_con_cada_intento(self, intentos: int, minutos: int) -> None:
        assert espera_tras_fallo(intentos) == timedelta(minutes=minutos)

    @pytest.mark.parametrize("intentos", [7, 8, 50, 10_000])
    def test_tiene_un_tope(self, intentos: int) -> None:
        assert espera_tras_fallo(intentos) == ESPERA_MAXIMA

    def test_el_tope_es_una_hora(self) -> None:
        assert timedelta(minutes=60) == ESPERA_MAXIMA

    @pytest.mark.parametrize("intentos", [0, -1])
    def test_exige_al_menos_un_intento(self, intentos: int) -> None:
        with pytest.raises(ValueError):
            espera_tras_fallo(intentos)


class TestMensajeDeError:
    def test_incluye_tipo_y_mensaje(self) -> None:
        assert mensaje_de_error(ValueError("columna faltante")) == "ValueError: columna faltante"

    def test_retira_datos_personales(self) -> None:
        assert mensaje_de_error(RuntimeError("falló a@b.mx")) == f"RuntimeError: falló {MARCA}"

    def test_recorta_a_un_largo_maximo(self) -> None:
        msg = mensaje_de_error(RuntimeError("x" * 5000), largo=100)
        assert len(msg) == 100
        assert msg.endswith("…")


class TestEntradaBitacora:
    def test_limpia_el_detalle_al_crearse(self) -> None:
        e = EntradaBitacora(accion="alta", detalle={"despues": {"contacto": "a@b.mx", "nombre": "Campaña A"}})
        assert e.detalle == {"despues": {"contacto": MARCA, "nombre": "Campaña A"}}

    def test_detalle_vacio_es_nulo(self) -> None:
        assert EntradaBitacora(accion="acceso").detalle is None

    @pytest.mark.parametrize("accion", ["", "  "])
    def test_accion_obligatoria(self, accion: str) -> None:
        with pytest.raises(ValueError, match="acción"):
            EntradaBitacora(accion=accion)

    def test_objeto_id_exige_objeto_tipo(self) -> None:
        with pytest.raises(ValueError, match="objeto_tipo"):
            EntradaBitacora(accion="cambio", objeto_id=3)
