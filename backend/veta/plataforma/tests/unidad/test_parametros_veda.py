"""Unidad: fecha de la jornada y días de veda de la campaña (E5, sesión 3; L-05, RF-G-08).

Bloquean los entregables con encuestas dentro de la veda. Son parámetros de la campaña porque el calendario
local del IEEZ sigue pendiente (L-06, L-07): se configuran sin programar (ADR-024).
"""

from datetime import date

import pytest

from veta.plataforma.dominio.configuracion import Parametros, ParametrosInvalidos, desde_valores


def test_por_omision_sin_jornada_y_tres_dias_de_veda() -> None:
    p = Parametros()
    assert (p.fecha_jornada, p.dias_veda) == (None, 3)


@pytest.mark.parametrize("valor", ["2027-06-06", date(2027, 6, 6)])
def test_la_jornada_se_configura_como_texto_o_fecha(valor: object) -> None:
    p = desde_valores(Parametros(), {"fecha_jornada": valor, "dias_veda": "4"})
    assert (p.fecha_jornada, p.dias_veda) == (date(2027, 6, 6), 4)


@pytest.mark.parametrize("vacio", ["", None])
def test_jornada_vacia_es_sin_jornada(vacio: object) -> None:
    con = Parametros(fecha_jornada=date(2027, 6, 6))
    assert desde_valores(con, {"fecha_jornada": vacio}).fecha_jornada is None


def test_la_jornada_viaja_como_texto_iso_en_la_bitacora() -> None:
    p = desde_valores(Parametros(), {"fecha_jornada": "2027-06-06"})
    assert p.como_dict()["fecha_jornada"] == "2027-06-06"
    assert Parametros().diferencias(p) == {"fecha_jornada": {"antes": None, "despues": "2027-06-06"}}


def test_fecha_invalida() -> None:
    with pytest.raises(ParametrosInvalidos):
        desde_valores(Parametros(), {"fecha_jornada": "6 de junio"})


def test_dias_de_veda_no_negativos() -> None:
    assert Parametros(dias_veda=0).dias_veda == 0
    with pytest.raises(ParametrosInvalidos):
        Parametros(dias_veda=-1)
