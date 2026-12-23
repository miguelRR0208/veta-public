"""Unidad: plazos de transparencia en días hábiles (M-07) y tablas de PDF (M-05, R7)."""

from datetime import date, timedelta

import pytest

from veta.ingesta.dominio.pdf import columnas_personales, encabezado_y_filas, fila_origen, normalizar_celdas
from veta.ingesta.dominio.transparencia import (
    dias_habiles_entre,
    es_habil,
    por_vencer,
    sumar_dias_habiles,
)

VIERNES = date(2026, 11, 6)
INHABIL = {date(2026, 11, 16)}  # un lunes declarado inhábil por el operador


def _contar_habiles(desde: date, hasta: date) -> int:
    dias = (hasta - desde).days
    return sum(1 for n in range(1, dias + 1) if es_habil(desde + timedelta(days=n), INHABIL))


def test_fin_de_semana_e_inhabiles_no_cuentan() -> None:
    assert VIERNES.weekday() == 4
    assert not es_habil(VIERNES + timedelta(days=1), INHABIL)
    assert not es_habil(date(2026, 11, 16), INHABIL)
    assert es_habil(date(2026, 11, 17), INHABIL)


@pytest.mark.parametrize("dias", [0, 1, 5, 10, 20])
def test_sumar_dias_habiles_es_el_inverso_de_contarlos(dias: int) -> None:
    limite = sumar_dias_habiles(VIERNES, dias, INHABIL)
    assert _contar_habiles(VIERNES, limite) == dias
    assert dias_habiles_entre(VIERNES, limite, INHABIL) == dias
    assert dias == 0 or es_habil(limite, INHABIL)


def test_por_vencer() -> None:
    limite = sumar_dias_habiles(VIERNES, 10, INHABIL)
    assert not por_vencer(VIERNES, limite, 3, INHABIL)
    tres_antes = next(
        VIERNES + timedelta(days=n)
        for n in range(30)
        if dias_habiles_entre(VIERNES + timedelta(days=n), limite, INHABIL) == 3
    )
    assert por_vencer(tres_antes, limite, 3, INHABIL)
    assert por_vencer(limite + timedelta(days=5), limite, 3, INHABIL)  # vencida también avisa
    with pytest.raises(ValueError):
        sumar_dias_habiles(VIERNES, -1, INHABIL)


def test_tabla_de_pdf_a_encabezado_y_filas() -> None:
    celdas = normalizar_celdas(
        [["Municipio", "Monto\nFAIS"], [None, "(pesos)"], ["Fresnillo", "1,234"], [None, None], ["Zacatecas"]]
    )
    assert celdas == [["Municipio", "Monto FAIS"], ["", "(pesos)"], ["Fresnillo", "1,234"], ["Zacatecas"]]
    encabezado, filas = encabezado_y_filas(celdas, 2)
    assert encabezado == ["Municipio", "Monto FAIS (pesos)"]
    assert filas == [["Fresnillo", "1,234"], ["Zacatecas", ""]]
    with pytest.raises(ValueError):
        encabezado_y_filas(celdas, 0)


def test_encabezado_personal_y_fila_de_origen_unica() -> None:
    assert columnas_personales(["Municipio", "CURP del beneficiario", "Monto"]) == ["CURP del beneficiario"]
    origenes = {fila_origen(p, t, f) for p in (1, 2, 12) for t in (1, 2) for f in (1, 2, 999)}
    assert len(origenes) == 3 * 2 * 3
