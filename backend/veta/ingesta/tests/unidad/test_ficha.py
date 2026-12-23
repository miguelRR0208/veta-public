"""Unidad: ficha obligatoria de cada versión de bronce (RT-02, regla `ficha_faltante` de RT-18).

Sin fuente, conjunto, versión, licencia, mecanismo y fecha de obtención, una versión no se procesa.
"""

from datetime import date

import pytest

from veta.ingesta.dominio.ficha import (
    CAMPOS_OBLIGATORIOS,
    FichaIncompleta,
    FichaVersion,
    es_huella_valida,
    validar_ficha,
)

COMPLETA = {
    "fuente": "F-01",
    "conjunto": "Conjunto de prueba",
    "version": "2025",
    "licencia": "Licencia de prueba",
    "mecanismo": "M-08",
    "fecha_obtencion": "2026-10-30",
}


def test_una_ficha_completa_da_la_ficha_tipada() -> None:
    ficha = validar_ficha(COMPLETA)

    assert ficha == FichaVersion(
        fuente="F-01",
        conjunto="Conjunto de prueba",
        version="2025",
        licencia="Licencia de prueba",
        mecanismo="M-08",
        fecha_obtencion=date(2026, 10, 30),
    )


def test_los_campos_opcionales_se_conservan() -> None:
    ficha = validar_ficha(
        {
            **COMPLETA,
            "fecha_publicacion": "2026-09-22",
            "fecha_corte": "2025-10-15",
            "url_origen": "https://x",
        }
    )

    assert ficha.fecha_publicacion == date(2026, 9, 22)
    assert ficha.fecha_corte == date(2025, 10, 15)
    assert ficha.url_origen == "https://x"


@pytest.mark.parametrize("campo", CAMPOS_OBLIGATORIOS)
def test_falta_un_campo_obligatorio(campo: str) -> None:
    datos = {k: v for k, v in COMPLETA.items() if k != campo}

    with pytest.raises(FichaIncompleta) as error:
        validar_ficha(datos)

    assert error.value.faltantes == (campo,)


@pytest.mark.parametrize("vacio", ["", "   ", None])
def test_un_campo_en_blanco_cuenta_como_faltante(vacio: object) -> None:
    with pytest.raises(FichaIncompleta) as error:
        validar_ficha({**COMPLETA, "licencia": vacio})

    assert error.value.faltantes == ("licencia",)


def test_se_reportan_todos_los_faltantes_en_orden() -> None:
    with pytest.raises(FichaIncompleta) as error:
        validar_ficha({})

    assert error.value.faltantes == CAMPOS_OBLIGATORIOS
    assert "licencia" in str(error.value)


@pytest.mark.parametrize("mecanismo", ["M-09", "M-1", "m-08", "archivo"])
def test_mecanismo_fuera_del_catalogo(mecanismo: str) -> None:
    with pytest.raises(ValueError, match="mecanismo"):
        validar_ficha({**COMPLETA, "mecanismo": mecanismo})


@pytest.mark.parametrize("fuente", ["F-1", "F-001", "INEGI", "f-01"])
def test_clave_de_fuente_invalida(fuente: str) -> None:
    with pytest.raises(ValueError, match="fuente"):
        validar_ficha({**COMPLETA, "fuente": fuente})


@pytest.mark.parametrize("campo", ["fecha_obtencion", "fecha_publicacion", "fecha_corte"])
def test_fecha_que_no_es_aaaa_mm_dd(campo: str) -> None:
    with pytest.raises(ValueError, match=campo):
        validar_ficha({**COMPLETA, campo: "30/10/2026"})


def test_la_ficha_se_vuelve_diccionario_para_guardarla() -> None:
    ficha = validar_ficha({**COMPLETA, "fecha_publicacion": "2026-09-22"})

    assert ficha.como_dict() == {
        **COMPLETA,
        "fecha_publicacion": "2026-09-22",
        "fecha_corte": None,
        "url_origen": None,
    }


@pytest.mark.parametrize(
    ("huella", "valida"),
    [
        ("e87c83c6613026dceaff44c1ac0e949926f6cf055b4522fa16cfa5bb1a594303", True),
        ("E87C83C6613026DCEAFF44C1AC0E949926F6CF055B4522FA16CFA5BB1A594303", False),
        ("e87c83c6", False),
        ("z" * 64, False),
        ("", False),
    ],
)
def test_huella_sha256_en_minusculas_de_64_caracteres(huella: str, valida: bool) -> None:
    assert es_huella_valida(huella) is valida
