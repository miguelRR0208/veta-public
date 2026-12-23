"""Evento de dominio (ADR-015): nombre `zona.accion`, carga JSON con ids y clave de idempotencia."""

import pytest

from veta.compartido.eventos import EventoDominio, EventoInvalido


def test_evento_valido_conserva_sus_datos() -> None:
    e = EventoDominio("fuente.version_cargada", {"version_id": 12, "conjunto": "EIC2025"}, "sha:abc+r1")
    assert e.nombre == "fuente.version_cargada"
    assert e.carga == {"version_id": 12, "conjunto": "EIC2025"}
    assert e.clave_idempotencia == "sha:abc+r1"


@pytest.mark.parametrize("nombre", ["", "sinpunto", "Fuente.Cargada", "a..b", ".a", "a.", "a.b c", "a.b-c"])
def test_nombre_debe_ser_zona_punto_accion_en_minusculas(nombre: str) -> None:
    with pytest.raises(EventoInvalido, match="nombre"):
        EventoDominio(nombre, {}, "k")


def test_acepta_nombres_con_guion_bajo() -> None:
    assert EventoDominio("plata.conjunto_validado", {}, "k").nombre == "plata.conjunto_validado"


@pytest.mark.parametrize("clave", ["", "   "])
def test_clave_de_idempotencia_obligatoria(clave: str) -> None:
    with pytest.raises(EventoInvalido, match="clave"):
        EventoDominio("a.b", {}, clave)


def test_carga_debe_ser_serializable_a_json() -> None:
    with pytest.raises(EventoInvalido, match="JSON"):
        EventoDominio("a.b", {"x": object()}, "k")


def test_carga_no_admite_datos_personales() -> None:
    with pytest.raises(EventoInvalido, match="personal"):
        EventoDominio("a.b", {"contacto": "persona@ejemplo.com"}, "k")


def test_evento_es_inmutable() -> None:
    e = EventoDominio("a.b", {}, "k")
    with pytest.raises(AttributeError):
        e.nombre = "c.d"  # type: ignore[misc]
