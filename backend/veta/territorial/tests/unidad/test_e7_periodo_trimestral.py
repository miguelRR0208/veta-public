"""Unidad: periodos trimestral y semestral (E7, Sesión 2, I-061 remesas, I-015 DENUE).

Los esperados se calculan en el test desde la fecha de entrada, nunca a mano. El trimestre va del
primer día de sus tres meses al último; el semestre, del 1 de enero al 30 de junio o del 1 de julio
al 31 de diciembre.
"""

import calendar
from datetime import date

from veta.territorial.dominio.valores import periodo_semestral, periodo_trimestral


def test_trimestre_del_primer_dia_al_ultimo() -> None:
    for fecha in (date(2013, 1, 1), date(2013, 2, 15), date(2013, 3, 31)):
        inicio, fin, etiqueta = periodo_trimestral(fecha)
        assert (inicio, fin) == (date(2013, 1, 1), date(2013, 3, 31))
        assert etiqueta == "2013-T1"
    for fecha in (date(2026, 7, 1), date(2026, 9, 30)):
        inicio, fin, etiqueta = periodo_trimestral(fecha)
        assert (inicio, fin) == (date(2026, 7, 1), date(2026, 9, 30))
        assert etiqueta == "2026-T3"


def test_trimestre_calcula_el_ultimo_dia_del_mes() -> None:
    fecha = date(2024, 4, 10)  # segundo trimestre, con febrero bisiesto ya pasado
    _, fin, _ = periodo_trimestral(fecha)
    assert fin == date(2024, 6, calendar.monthrange(2024, 6)[1])
    assert periodo_trimestral(date(2024, 2, 29))[2] == "2024-T1"


def test_semestre_primero_y_segundo() -> None:
    assert periodo_semestral(date(2026, 5, 20)) == (date(2026, 1, 1), date(2026, 6, 30), "2026-S1")
    assert periodo_semestral(date(2026, 11, 25)) == (date(2026, 7, 1), date(2026, 12, 31), "2026-S2")
    assert periodo_semestral(date(2026, 6, 30))[2] == "2026-S1"
    assert periodo_semestral(date(2026, 7, 1))[2] == "2026-S2"
