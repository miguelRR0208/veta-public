"""Unidad: la puerta de equivalencias (E7, Sesión 2, RT-14, IC-15).

Una clave externa sin equivalencia sembrada detiene su registro, nombrando la clave. El mapa que
devuelve cubre todas las claves pedidas, sin duplicar las repetidas.
"""

import pytest

from veta.territorial.dominio.equivalencias import SerieSinEquivalencia, exigir_equivalencias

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
