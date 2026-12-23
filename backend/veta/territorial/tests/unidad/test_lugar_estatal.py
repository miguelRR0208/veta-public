"""Unidad: lugar en el estado según el sentido del indicador (RF-M1-03). 1 es el mejor lugar.

- «Más es mejor» y «neutro»: el valor más alto es el lugar 1 (en neutro solo ordena, no califica).
- «Más es peor»: el valor más bajo es el lugar 1.
- Empates comparten lugar y el siguiente salta (como RANK); los vacíos no tienen lugar.
La vista `lectura.indicador_territorio` aplica la misma regla en SQL; la integración compara ambas.
"""

from decimal import Decimal

import pytest

from veta.territorial.dominio.comparacion import diferencia, lugar_estatal

VALORES = {"a": Decimal("75.7"), "b": Decimal("40.1"), "c": Decimal("75.7"), "d": None, "e": Decimal("10")}


@pytest.mark.parametrize("sentido", ["mas_es_mejor", "neutro"])
def test_el_mas_alto_es_primero(sentido: str) -> None:
    assert lugar_estatal(VALORES, sentido) == {"a": 1, "c": 1, "b": 3, "e": 4, "d": None}


def test_en_mas_es_peor_el_mas_bajo_es_primero() -> None:
    assert lugar_estatal(VALORES, "mas_es_peor") == {"e": 1, "b": 2, "a": 3, "c": 3, "d": None}


def test_sentido_desconocido() -> None:
    with pytest.raises(ValueError, match="sentido"):
        lugar_estatal(VALORES, "otro")


def test_diferencia_contra_el_estado() -> None:
    assert diferencia(Decimal("75.7"), Decimal("70.2")) == Decimal("5.5")
    assert diferencia(None, Decimal("70.2")) is None
    assert diferencia(Decimal("75.7"), None) is None
