"""Unidad: reglas de un indicador del registro canónico (IC-14; R11)."""

from typing import Any

import pytest

from veta.territorial.dominio.indicadores import IndicadorInvalido, validar_indicador

BASE: dict[str, Any] = {
    "clave": "I-090.PCN_VPH_INTER",
    "clave_catalogo": "I-090",
    "nombre": "Porcentaje de viviendas particulares habitadas donde se dispone de Internet",
    "definicion": "Número de viviendas donde se dispone de Internet por cada cien viviendas.",
    "unidad": "porcentaje",
    "denominador": "viviendas",
}


def test_un_indicador_completo_es_valido() -> None:
    validar_indicador(**BASE)
    validar_indicador(**{**BASE, "clave": "I-090", "unidad": "personas", "denominador": None})


@pytest.mark.parametrize("clave", ["I-90", "I-0900", "X-090", "I-090.", "I-090.pcn minúscula", "I-090-PCN"])
def test_clave_con_patron(clave: str) -> None:
    with pytest.raises(IndicadorInvalido, match="clave"):
        validar_indicador(**{**BASE, "clave": clave})


def test_la_clave_del_catalogo_es_el_prefijo_de_la_clave() -> None:
    with pytest.raises(IndicadorInvalido, match="catálogo"):
        validar_indicador(**{**BASE, "clave_catalogo": "I-091"})


@pytest.mark.parametrize("unidad", ["porcentaje", "tasa_100mil"])
def test_porcentajes_y_tasas_exigen_denominador(unidad: str) -> None:
    with pytest.raises(IndicadorInvalido, match="denominador"):
        validar_indicador(**{**BASE, "unidad": unidad, "denominador": " "})


@pytest.mark.parametrize("campo", ["nombre", "definicion"])
def test_nombre_y_definicion_obligatorios(campo: str) -> None:
    with pytest.raises(IndicadorInvalido, match=campo):
        validar_indicador(**{**BASE, campo: ""})
