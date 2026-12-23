"""Unidad: cómo se cuenta un área del DENUE sin duplicar (E7, Sesión 3, R11).

Con la actividad «0» la API devuelve sector, subsector y rama a la vez; cada establecimiento sale una vez
por nivel. Verificado con Fresnillo (32010) el 8 nov 2026: 23 sectores, 97 subsectores y 316 ramas
suman 10,422 cada nivel.
"""

from decimal import Decimal

import pytest

from veta.compartido.denue_niveles import nivel_de_actividad, total_del_area


def test_el_nivel_es_la_longitud_de_la_clave() -> None:
    assert [nivel_de_actividad(c) for c in ("11", "111", "1121", "46411", "464111")] == [2, 3, 4, 5, 6]


def test_una_clave_que_no_es_de_actividad_se_rechaza() -> None:
    for clave in ("0", "1", "1234567", "4a", "", "46 "):
        with pytest.raises(ValueError, match="clave de 2 a 6"):
            nivel_de_actividad(clave)


def test_el_total_es_el_del_sector_cuando_todos_los_niveles_cuadran() -> None:
    assert total_del_area("32010", {2: 10422, 3: 10422, 4: 10422}) == 10422
    assert total_del_area("32010", {2: Decimal(7)}) == Decimal(7)  # un solo nivel también vale
    assert total_del_area("32010", {2: 0, 3: 0}) == 0  # cero es un dato, no un hueco


def test_un_nivel_que_no_suma_lo_mismo_se_detiene_nombrando_el_nivel() -> None:
    with pytest.raises(ValueError, match=r"no cuadran.*sector suma 10 .*nivel de 3 dígitos suma 12"):
        total_del_area("32010", {2: 10, 3: 12})


def test_sin_nivel_de_sector_no_se_cuenta() -> None:
    with pytest.raises(ValueError, match="sector"):
        total_del_area("32010", {3: 10, 4: 10})
