"""Unidad: periodo de una quincena del Monitor de Sequía (E7, Sesión 1, Q5).

Los esperados se calculan en el test desde la fecha de entrada (`calendar.monthrange` para el último
día del mes), nunca a mano. La quincena 1 va del 1 al 15; la 2, del 16 a fin de mes.
"""

import calendar
from datetime import date

from veta.territorial.dominio.valores import periodo_de_quincena


def test_quincena_1_del_1_al_15() -> None:
    fecha = date(2026, 1, 3)
    inicio, fin, etiqueta = periodo_de_quincena(fecha)
    assert (inicio, fin) == (date(fecha.year, fecha.month, 1), date(fecha.year, fecha.month, 15))
    assert etiqueta == f"{fecha.year}-{fecha.month:02d}-Q1"


def test_quincena_2_del_16_a_fin_de_mes() -> None:
    for fecha in (date(2026, 2, 16), date(2026, 2, 28), date(2026, 1, 31), date(2024, 2, 29)):
        inicio, fin, etiqueta = periodo_de_quincena(fecha)
        ultimo = calendar.monthrange(fecha.year, fecha.month)[1]
        assert (inicio, fin) == (
            date(fecha.year, fecha.month, 16),
            date(fecha.year, fecha.month, ultimo),
        )
        assert etiqueta == f"{fecha.year}-{fecha.month:02d}-Q2"


def test_el_limite_es_el_dia_15() -> None:
    assert periodo_de_quincena(date(2026, 3, 15))[2].endswith("Q1")
    assert periodo_de_quincena(date(2026, 3, 16))[2].endswith("Q2")
