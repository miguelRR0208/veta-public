"""Unidad: armar el valor canónico de un indicador (IC-14) y su periodo desde la fecha de corte."""

from datetime import date
from decimal import Decimal

import pytest

from veta.territorial.dominio.valores import ValorInvalido, armar_valor, periodo_de_corte

ESTIMADORES = {
    "valor": "75.74",
    "error_estandar": "0.25",
    "limite_inferior": "75.33",
    "limite_superior": "76.16",
    "cv": "0.33",
}


def test_los_estimadores_pasan_a_decimal_exacto() -> None:
    v = armar_valor(ESTIMADORES, marcas=[], censo_completo=False, muestra_insuficiente=False)
    assert (v.valor, v.error_estandar, v.limite_inferior, v.limite_superior, v.cv) == (
        Decimal("75.74"),
        Decimal("0.25"),
        Decimal("75.33"),
        Decimal("76.16"),
        Decimal("0.33"),
    )
    assert v.marcas == ()


def test_los_vacios_quedan_vacios() -> None:
    v = armar_valor(
        {k: None for k in ESTIMADORES}, marcas=[], censo_completo=False, muestra_insuficiente=False
    )
    assert v.valor is None and v.cv is None


def test_las_marcas_se_juntan_sin_repetir_y_en_orden() -> None:
    v = armar_valor(
        ESTIMADORES,
        marcas=["precision_baja", "precision_baja"],
        censo_completo=True,
        muestra_insuficiente=True,
    )
    assert v.marcas == ("precision_baja", "censo_completo", "cuestionado")


def test_un_estimador_ilegible_no_se_adivina() -> None:
    with pytest.raises(ValorInvalido, match="cv"):
        armar_valor({**ESTIMADORES, "cv": "abc"}, marcas=[], censo_completo=False, muestra_insuficiente=False)


def test_el_periodo_es_la_fecha_de_corte() -> None:
    assert periodo_de_corte(date(2025, 10, 15)) == (date(2025, 10, 15), date(2025, 10, 15), "2025")
