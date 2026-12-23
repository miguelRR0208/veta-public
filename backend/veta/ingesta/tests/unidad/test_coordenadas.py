"""Unidad: coordenadas en grados, minutos y segundos como las publica el ITER 2020 del INEGI.

Se convierten a grados decimales sin pérdida (Decimal); oeste y sur son negativos. Lo que no tiene la forma
esperada, o tiene minutos o segundos imposibles, es ilegible: no se adivina (R11).
"""

from decimal import Decimal

import pytest

from veta.ingesta.dominio.coordenadas import CoordenadaIlegible, dms_a_decimal


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("103°05'28.284\" W", -(Decimal(103) + Decimal(5) / 60 + Decimal("28.284") / 3600)),
        ("21°28'15.157\" N", Decimal(21) + Decimal(28) / 60 + Decimal("15.157") / 3600),
        ("102°00'00\" W", Decimal(-102)),
        ("22°30'0.5\" S", -(Decimal(22) + Decimal(30) / 60 + Decimal("0.5") / 3600)),
        (" 103°05'28.284\"  W ", -(Decimal(103) + Decimal(5) / 60 + Decimal("28.284") / 3600)),
    ],
)
def test_conversion_exacta(texto: str, esperado: Decimal) -> None:
    assert dms_a_decimal(texto) == esperado


@pytest.mark.parametrize("texto", [None, "", "   "])
def test_vacia_es_none(texto: str | None) -> None:
    assert dms_a_decimal(texto) is None


@pytest.mark.parametrize(
    "texto",
    ["103.0911", "103°65'00\" W", "103°05'60\" W", "103°05'28\" X", "abc", "103 05 28 W", "-103°05'28\" W"],
)
def test_lo_que_no_cuadra_es_ilegible(texto: str) -> None:
    with pytest.raises(CoordenadaIlegible):
        dms_a_decimal(texto)
