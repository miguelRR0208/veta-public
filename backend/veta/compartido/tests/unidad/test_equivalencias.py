"""Unidad: la puerta de equivalencias vive en compartido (arreglo hexagonal, E7).

La regla es pura y la comparten ingesta (el procesador Banxico) y territorial (sus
equivalencias): una clave externa sin equivalencia sembrada detiene su registro, nombrando
la clave. Compartido está debajo de todos los módulos, así que ambos pueden usarla sin
invertir el sentido de las dependencias.
"""

import pytest

from veta.compartido.equivalencias import SerieSinEquivalencia, exigir_equivalencias

MAPA = {"SE29701": "32", "SE43616": "32001", "SE43617": "32002"}


def test_todas_con_equivalencia_devuelven_el_mapa() -> None:
    assert exigir_equivalencias(["SE29701", "SE43616"], MAPA) == {
        "SE29701": "32",
        "SE43616": "32001",
    }


def test_una_clave_repetida_no_se_vuelve_a_revisar() -> None:
    assert exigir_equivalencias(["SE43616", "SE43616", "SE43617"], MAPA) == {
        "SE43616": "32001",
        "SE43617": "32002",
    }


def test_sin_equivalencia_se_detiene_nombrando_la_clave() -> None:
    with pytest.raises(SerieSinEquivalencia, match="SE43674"):
        exigir_equivalencias(["SE43616", "SE43674"], MAPA)


def test_la_primera_que_falta_es_la_que_se_nombra() -> None:
    with pytest.raises(SerieSinEquivalencia, match="SE99999"):
        exigir_equivalencias(["SE99999", "SE43674"], MAPA)
