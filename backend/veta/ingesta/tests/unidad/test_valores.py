"""Unidad: conversión de valores leídos de un archivo (RT-18, `valor_ilegible`).

Los números oficiales se guardan como Decimal, sin pérdida por redondeo. Lo que no se puede leer sin
adivinar se declara ilegible: nunca se inventa un valor (R11).
"""

from decimal import Decimal

import pytest

from veta.ingesta.dominio.valores import NULOS_INEGI, convertir


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("45.6", Decimal("45.6")),
        ("45.6%", Decimal("45.6")),
        (" 45.6 % ", Decimal("45.6")),
        ("45,6", Decimal("45.6")),
        ("1681468", Decimal("1681468")),
        ("1 681 468", Decimal("1681468")),
        ("1 681 468", Decimal("1681468")),
        ("1,681,468", Decimal("1681468")),
        ("1,681,468.25", Decimal("1681468.25")),
        ("1.681.468,25", Decimal("1681468.25")),
        ("-3.5", Decimal("-3.5")),
        ("0", Decimal("0")),
        ("19281.56", Decimal("19281.56")),
    ],
)
def test_se_leen_los_formatos_comunes(texto: str, esperado: Decimal) -> None:
    lectura = convertir(texto)
    assert lectura.legible
    assert lectura.valor == esperado
    assert lectura.marca is None


@pytest.mark.parametrize(
    "texto", ["abc", "45.6.7", "1,234", "12,345", "NaN", "Infinity", "1e5", "--3", "4 5,6"]
)
def test_lo_que_no_se_puede_leer_sin_adivinar_es_ilegible(texto: str) -> None:
    lectura = convertir(texto)
    assert not lectura.legible
    assert lectura.valor is None


@pytest.mark.parametrize(("texto", "marca"), [("NA", None), ("N/D", None), ("*", "reservado"), ("", None)])
def test_los_nulos_declarados_por_la_fuente_son_vacios_legibles(texto: str, marca: str | None) -> None:
    lectura = convertir(texto)
    assert lectura.legible
    assert lectura.valor is None
    assert lectura.marca == marca


def test_none_es_vacio() -> None:
    lectura = convertir(None)
    assert lectura.legible
    assert lectura.valor is None


def test_los_nulos_dependen_de_la_fuente() -> None:
    assert "*" in NULOS_INEGI
    assert not convertir("*", nulos={}).legible
    assert convertir("SD", nulos={"SD": None}).valor is None
