"""Unidad: corrección controlada de la ficha de una versión (ADR-041).

Solo se corrigen datos que describen el archivo y pueden capturarse mal (versión, licencia, URL y fechas);
lo que identifica al archivo o decide cómo se procesa (fuente, conjunto, mecanismo) no cambia.
"""

from datetime import date

import pytest

from veta.ingesta.dominio.ficha import CAMPOS_CORREGIBLES, corregir_ficha, validar_ficha

FICHA = validar_ficha(
    {
        "fuente": "F-01",
        "conjunto": "Prueba",
        "version": "2025",
        "licencia": "Licencia",
        "mecanismo": "M-08",
        "fecha_obtencion": "2025-10-31",
    }
)


def test_corrige_fechas_y_devuelve_el_antes_y_el_despues() -> None:
    nueva, antes, despues = corregir_ficha(
        FICHA, {"fecha_obtencion": "2026-10-31", "fecha_corte": "2025-07-31"}
    )

    assert nueva.fecha_obtencion == date(2026, 10, 31)
    assert nueva.fecha_corte == date(2025, 7, 31)
    assert antes == {"fecha_obtencion": "2025-10-31", "fecha_corte": None}
    assert despues == {"fecha_obtencion": "2026-10-31", "fecha_corte": "2025-07-31"}


@pytest.mark.parametrize("campo", ["fuente", "conjunto", "mecanismo", "sha256", "otro"])
def test_no_se_corrige_lo_que_identifica_al_archivo(campo: str) -> None:
    with pytest.raises(ValueError, match=campo):
        corregir_ficha(FICHA, {campo: "x"})


def test_sin_cambios_reales_no_hay_correccion() -> None:
    with pytest.raises(ValueError, match="sin cambios"):
        corregir_ficha(FICHA, {"version": "2025"})


def test_la_ficha_corregida_se_valida_completa() -> None:
    with pytest.raises(ValueError, match="fecha_obtencion"):
        corregir_ficha(FICHA, {"fecha_obtencion": "31/10/2026"})
    with pytest.raises(ValueError, match="licencia"):
        corregir_ficha(FICHA, {"licencia": ""})


def test_un_campo_opcional_se_puede_vaciar() -> None:
    con_corte, _, _ = corregir_ficha(FICHA, {"fecha_corte": "2025-07-31"})
    sin_corte, antes, despues = corregir_ficha(con_corte, {"fecha_corte": ""})
    assert sin_corte.fecha_corte is None
    assert (antes, despues) == ({"fecha_corte": "2025-07-31"}, {"fecha_corte": None})


def test_campos_corregibles() -> None:
    assert set(CAMPOS_CORREGIBLES) == {
        "version",
        "licencia",
        "url_origen",
        "fecha_obtencion",
        "fecha_publicacion",
        "fecha_corte",
    }
