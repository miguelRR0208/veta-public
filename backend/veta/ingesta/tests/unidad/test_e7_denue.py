"""Unidad: DENUE por API, método Cuantificar (E7, Sesión 3, Q6, R4).

La API del DENUE (INEGI) con `Cuantificar` devuelve solo conteos por área y actividad:
`{"AE", "AG", "Total"}`, sin ningún registro ni dato personal. VETA solo lee esos tres
campos (RT-13): nunca llegan nombres, domicilios ni contactos. El ejemplo de la respuesta es
el de la página oficial de la API del DENUE
(https://www.inegi.org.mx/servicios/api_denue.html, método Cuantificar).
"""

import pytest

from veta.ingesta.dominio.denue import (
    COLUMNAS_CUANTIFICAR,
    interpretar_cuantificar,
    url_cuantificar,
)

BASE = "https://www.inegi.org.mx/app/api/denue/v1/consulta/"
AREAS = ["32001", "32002"]


def _respuesta() -> list[dict]:
    # Ejemplo exacto de la página oficial del INEGI (actividades 111 y 112, áreas 01001 y 01005).
    return [
        {"AE": "111", "AG": "01001", "Total": "0"},
        {"AE": "111", "AG": "01005", "Total": "0"},
        {"AE": "112", "AG": "01001", "Total": "4"},
        {"AE": "112", "AG": "01005", "Total": "1"},
    ]


def test_url_reproduce_el_ejemplo_de_la_documentacion_del_inegi() -> None:
    url = url_cuantificar(BASE, "111,112", ["01001", "01005"], "0", "TOKEN")
    assert url == (
        "https://www.inegi.org.mx/app/api/denue/v1/consulta/Cuantificar/111,112/01001,01005/0/TOKEN"
    )


def test_url_de_zacatecas_con_las_58_areas() -> None:
    areas = [f"320{n:02d}" for n in range(1, 59)]
    url = url_cuantificar(BASE, "0", areas, "0", "TOKEN")
    assert url.startswith("https://www.inegi.org.mx/app/api/denue/v1/consulta/Cuantificar/0/32001,")
    assert url.endswith(",32058/0/TOKEN")
    assert len(url.split("/")[10].split(",")) == 58  # el segmento de áreas, después de Cuantificar/0


def test_url_acepta_area_estatal_o_de_localidad() -> None:
    # La API admite áreas de 2 (entidad), 5 (municipio) o 9 dígitos (localidad); VETA usa
    # municipios, y eso lo exige la validación de la configuración, no la URL.
    url = url_cuantificar(BASE, "0", ["32"], "0", "TOKEN")
    assert "/Cuantificar/0/32/0/TOKEN" in url
    assert "/Cuantificar/0/320010001/0/TOKEN" in url_cuantificar(BASE, "0", ["320010001"], "0", "TOKEN")


def test_url_rechaza_parametros_fuera_de_dominio() -> None:
    with pytest.raises(ValueError, match="actividad"):
        url_cuantificar(BASE, "1", AREAS, "0", "TOKEN")
    with pytest.raises(ValueError, match="actividad"):
        url_cuantificar(BASE, "1234567", AREAS, "0", "TOKEN")
    with pytest.raises(ValueError, match="rea"):
        url_cuantificar(BASE, "0", ["3200"], "0", "TOKEN")  # 4 dígitos: ni entidad ni municipio
    with pytest.raises(ValueError, match="rea"):
        url_cuantificar(BASE, "0", ["32001", "32001"], "0", "TOKEN")  # repetida
    with pytest.raises(ValueError, match="rea"):
        url_cuantificar(BASE, "0", [], "0", "TOKEN")
    with pytest.raises(ValueError, match="estrato"):
        url_cuantificar(BASE, "0", AREAS, "8", "TOKEN")
    with pytest.raises(ValueError, match="token"):
        url_cuantificar(BASE, "0", AREAS, "0", "")


def test_interpretar_suma_por_area_y_solo_lee_los_tres_campos() -> None:
    conteos = interpretar_cuantificar(_respuesta(), "111,112", ["01001", "01005"], "0")
    assert conteos == {"01001": 4, "01005": 1}  # 0 + 4 y 0 + 1 por actividad
    assert set(COLUMNAS_CUANTIFICAR) == {"AE", "AG", "Total"}


def test_interpretar_acepta_el_cero_como_dato() -> None:
    sector_vacio = [{"AE": "11", "AG": "32001", "Total": "0"}, {"AE": "111", "AG": "32001", "Total": "0"}]
    conteos = interpretar_cuantificar(sector_vacio, "0", ["32001"], "0")
    assert conteos == {"32001": 0}


def test_interpretar_rechaza_respuestas_que_no_son_conteos() -> None:
    with pytest.raises(ValueError, match="lista"):
        interpretar_cuantificar({"AE": "111"}, "111", ["01001"], "0")
    with pytest.raises(ValueError, match="Total"):
        interpretar_cuantificar([{"AE": "111", "AG": "01001", "Total": "muchos"}], "111", ["01001"], "0")
    with pytest.raises(ValueError, match="Total"):
        interpretar_cuantificar([{"AE": "111", "AG": "01001", "Total": "-1"}], "111", ["01001"], "0")
    with pytest.raises(ValueError, match="rea"):
        interpretar_cuantificar([{"AE": "111", "AG": "99999", "Total": "1"}], "111", ["01001"], "0")
    with pytest.raises(ValueError, match="AE"):
        interpretar_cuantificar([{"AE": "999", "AG": "01001", "Total": "1"}], "111", ["01001"], "0")
    with pytest.raises(ValueError, match="AE"):
        interpretar_cuantificar([{"AG": "01001", "Total": "1"}], "111", ["01001"], "0")


def _jerarquia() -> list[dict]:
    # La forma real de la API con la actividad «0» (verificada con Fresnillo el 8 nov 2026): sector,
    # subsector y rama, y cada nivel suma lo mismo porque cada establecimiento sale una vez por nivel.
    return [
        {"AE": "11", "AG": "01001", "Total": "7"},
        {"AE": "111", "AG": "01001", "Total": "0"},
        {"AE": "112", "AG": "01001", "Total": "4"},
        {"AE": "114", "AG": "01001", "Total": "3"},
        {"AE": "1121", "AG": "01001", "Total": "4"},
        {"AE": "1141", "AG": "01001", "Total": "3"},
        {"AE": "46", "AG": "01001", "Total": "5"},
        {"AE": "464", "AG": "01001", "Total": "5"},
        {"AE": "4641", "AG": "01001", "Total": "5"},
    ]


def test_con_la_actividad_cero_se_cuenta_el_nivel_de_sector_sin_duplicar() -> None:
    conteos = interpretar_cuantificar(_jerarquia(), "0", ["01001"], "0")
    assert conteos == {"01001": 12}  # 7 + 5 de los sectores; sumar todas las filas daría 36 (el triple)


def test_con_la_actividad_cero_los_niveles_que_no_cuadran_se_detienen() -> None:
    descuadrada = [*_jerarquia(), {"AE": "465", "AG": "01001", "Total": "9"}]  # subsector que sobra
    with pytest.raises(ValueError, match="no cuadran"):
        interpretar_cuantificar(descuadrada, "0", ["01001"], "0")


def test_con_la_actividad_cero_sin_nivel_de_sector_se_detiene() -> None:
    sin_sector = [fila for fila in _jerarquia() if len(fila["AE"]) != 2]
    with pytest.raises(ValueError, match="sector"):
        interpretar_cuantificar(sin_sector, "0", ["01001"], "0")


def test_con_la_actividad_cero_una_actividad_repetida_o_invalida_se_detiene() -> None:
    with pytest.raises(ValueError, match="repite"):
        interpretar_cuantificar(
            [*_jerarquia(), {"AE": "11", "AG": "01001", "Total": "7"}], "0", ["01001"], "0"
        )
    with pytest.raises(ValueError, match="clave de 2 a 6"):
        interpretar_cuantificar([{"AE": "0", "AG": "01001", "Total": "1"}], "0", ["01001"], "0")


def test_con_actividades_pedidas_varias_filas_por_area_si_se_suman() -> None:
    # Con actividades explícitas, una fila por actividad es lo esperado (ejemplo oficial del INEGI).
    conteos = interpretar_cuantificar(_respuesta(), "111,112", ["01001", "01005"], "0")
    assert conteos == {"01001": 4, "01005": 1}
