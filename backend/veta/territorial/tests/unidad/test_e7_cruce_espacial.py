"""Unidad: cruces espaciales con PostGIS (E7, Sesión 3, RT-14, IC-15, ADR-015).

El dominio es puro y trabaja con áreas en metros cuadrados (EPSG:6372), no con geometrías:
la intersección la calcula PostGIS en el repositorio. Los polígonos sintéticos de área conocida
son los números de entrada: un acuífero de 100 km² con 25 km² dentro de un municipio cubre el
25 % de ese municipio. Las proporciones se guardan con 6 decimales (`numeric(7,6)`).
"""

from decimal import Decimal

import pytest

from veta.territorial.dominio.cruce_espacial import (
    METODOS,
    TIPOS_UNIDAD,
    TOLERANCIA_SUMA,
    cubre_total,
    hay_que_recalcular,
    metodo_para,
    proporcion,
    suma_valida,
    validar_suma,
)

KM2 = Decimal(1_000_000)


def test_proporcion_de_area_conocida() -> None:
    assert proporcion(25 * KM2, 100 * KM2) == Decimal("0.250000")
    assert proporcion(100 * KM2, 100 * KM2) == Decimal("1.000000")
    assert proporcion(0, 100 * KM2) == Decimal("0.000000")
    # El redondeo a 6 decimales se calcula desde las áreas, nunca se escribe a mano.
    assert proporcion(Decimal("1"), Decimal("3")) == Decimal("0.333333")


def test_proporcion_rechaza_areas_imposibles() -> None:
    with pytest.raises(ValueError, match="área de la unidad"):
        proporcion(10, 0)
    with pytest.raises(ValueError, match="área de la unidad"):
        proporcion(10, -5)
    with pytest.raises(ValueError, match="intersección"):
        proporcion(-1, 100)
    with pytest.raises(ValueError, match="intersección"):
        proporcion(101, 100)


def test_metodo_segun_tipo_y_territorio() -> None:
    assert metodo_para("acuifero", territorio_es_punto=False) == "interseccion_area"
    assert metodo_para("cobertura_movil", territorio_es_punto=False) == "interseccion_area"
    assert metodo_para("nucleo_agrario", territorio_es_punto=False) == "interseccion_area"
    assert metodo_para("acuifero", territorio_es_punto=True) == "punto_en_poligono"
    assert metodo_para("nucleo_agrario", territorio_es_punto=True) == "punto_en_poligono"
    with pytest.raises(ValueError, match="tipo de unidad"):
        metodo_para("municipio", territorio_es_punto=False)


def test_tipos_y_metodos_son_los_del_diccionario() -> None:
    assert TIPOS_UNIDAD == ("acuifero", "nucleo_agrario", "cobertura_movil", "otro")
    assert METODOS == ("interseccion_area", "punto_en_poligono")


def test_suma_de_proporciones_cubre_la_unidad() -> None:
    assert validar_suma({"32001": Decimal("0.5"), "32002": Decimal("0.25"), "32003": Decimal("0.25")})
    assert cubre_total(Decimal("1.000000"))
    assert cubre_total(Decimal("0.999999"))  # error de redondeo a 6 decimales
    assert not cubre_total(Decimal("0.999800"))


def test_suma_parcial_es_valida_pero_no_cubre() -> None:
    # Un acuífero que se sale del estado: los municipios de Zacatecas suman menos de 1.
    # No se inventa el resto: se guarda y se anota como cobertura parcial.
    assert suma_valida(Decimal("0.400000"))
    assert validar_suma({"32001": Decimal("0.4"), "32002": Decimal("0.4")}) is False


def test_suma_imposible_se_detiene() -> None:
    with pytest.raises(ValueError, match="suman"):
        validar_suma({"32001": Decimal("0.6"), "32002": Decimal("0.6")})
    with pytest.raises(ValueError, match="suman"):
        validar_suma({})
    with pytest.raises(ValueError, match="suman"):
        validar_suma({"32001": Decimal("1.000101")})


def test_tolerancia_de_suma_cubre_el_redondeo_de_58_municipios() -> None:
    # 58 proporciones redondeadas a 6 decimales se desvían como mucho 58 * 0.5e-6.
    assert Decimal("0.000029") <= TOLERANCIA_SUMA


def test_recalculo_solo_cuando_cambia_alguna_version() -> None:
    registrados = {(7, 3), (7, 4)}
    assert hay_que_recalcular((7, 3), registrados) is False
    assert hay_que_recalcular((8, 4), registrados) is True  # cambió la versión de la unidad
    assert hay_que_recalcular((7, 5), registrados) is True  # cambió la versión del Marco
    assert hay_que_recalcular((7, 3), set()) is True
