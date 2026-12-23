"""Unidad: lectura de lo que responden las fuentes (E6): fechas, sobre de API y enlaces de una página."""

from datetime import UTC, date, datetime

import pytest

from veta.ingesta.dominio import respuestas as r


def test_fechas_de_las_fuentes() -> None:
    assert r.fecha_http("Wed, 21 Oct 2026 07:28:00 GMT") == datetime(2026, 10, 21, 7, 28, tzinfo=UTC)
    assert r.fecha_http("no es fecha") is None
    assert r.fecha_banxico("01/04/2026") == date(2026, 4, 1)
    assert r.fecha_banxico("2026-04-01") is None
    tarde = r.fecha_lastupdate("24/09/2026 03:15:00 p. m.")
    assert tarde == datetime(2026, 9, 24, 15, 15, tzinfo=r.HORA_CENTRO)
    assert r.fecha_lastupdate("24/09/2026 12:00:00 a. m.") == datetime(
        2026, 9, 24, 0, 0, tzinfo=r.HORA_CENTRO
    )
    assert r.fecha_lastupdate("") is None


@pytest.mark.parametrize(
    ("periodo", "corte"),
    [("2025", date(2025, 12, 31)), ("2024/02", date(2024, 2, 29)), ("2025/13", None), ("T1 2025", None)],
)
def test_corte_de_periodo(periodo: str, corte: date | None) -> None:
    assert r.corte_de_periodo(periodo) == corte


BANXICO = {
    "bmx": {
        "series": [
            {"idSerie": "SE1", "titulo": "A", "datos": [{"fecha": "01/01/2026", "dato": "1.5"}]},
            {"idSerie": "SE2", "titulo": "B", "datos": [{"fecha": "01/04/2026", "dato": "N/E"}]},
        ]
    }
}


def test_registros_por_ruta_recorren_listas() -> None:
    assert [d["fecha"] for d in r.registros(BANXICO, "bmx.series.datos")] == ["01/01/2026", "01/04/2026"]
    assert r.registros(BANXICO, "bmx.nada") == []


def test_columnas_del_sobre_solo_campos_simples() -> None:
    contenido = r.sobre("banxico", [("https://x/1", BANXICO)], ["bmx.series", "bmx.series.datos"])
    assert r.columnas_de_sobre(contenido) == {
        "bmx.series": ["idSerie", "titulo"],
        "bmx.series.datos": ["fecha", "dato"],
    }


def test_sobre_invalido_o_vacio() -> None:
    with pytest.raises(ValueError, match="veta-api-1"):
        r.columnas_de_sobre({"bmx": {}})
    with pytest.raises(ValueError, match="registros"):
        r.columnas_de_sobre(r.sobre("banxico", [("u", {"bmx": {"series": []}})], ["bmx.series"]))


HTML = """<html><body>
<a href="/docs/Base_de_Datos_de_Inclusion_Financiera_202512.xlsx">dic</a>
<a href='https://otro.mx/Base_de_Datos_de_Inclusion_Financiera_202603.xlsx'>mar</a>
<a href="Base%20de%20Datos_202509.xlsx">sep</a>
<a>sin enlace</a><a href="/docs/Base_de_Datos_de_Inclusion_Financiera_202512.xlsx">repetido</a>
</body></html>"""


def test_enlaces_resueltos_contra_la_pagina() -> None:
    lista = r.enlaces(HTML, "https://www.cnbv.gob.mx/Paginas/p.aspx")
    assert lista[0] == "https://www.cnbv.gob.mx/docs/Base_de_Datos_de_Inclusion_Financiera_202512.xlsx"
    assert lista[2] == "https://www.cnbv.gob.mx/Paginas/Base%20de%20Datos_202509.xlsx"


def test_elegir_enlace_por_grupo_mayor_primero_o_ultimo() -> None:
    lista = r.enlaces(HTML, "https://www.cnbv.gob.mx/Paginas/p.aspx")
    patron = r"Inclusion_Financiera_(\d{6})\.xlsx$"
    assert r.elegir_enlace(lista, patron).endswith("_202603.xlsx")  # type: ignore[union-attr]
    assert r.elegir_enlace(lista, patron, "primero").endswith("_202512.xlsx")  # type: ignore[union-attr]
    assert r.elegir_enlace(lista, r"Base de Datos_(\d+)\.xlsx").endswith("202509.xlsx")  # type: ignore[union-attr]
    assert r.elegir_enlace(lista, r"\.pdf$") is None


def test_enlaces_en_un_arreglo_de_javascript() -> None:
    html = (
        '<script>var x = [["2026","Marzo","/img/i.png","/Inclusión/BasesDeDatos/Base_202603.xlsx"]];</script>'
    )
    lista = r.enlaces(html, "https://www.cnbv.gob.mx/Inclusión/Paginas/p.aspx")
    assert "https://www.cnbv.gob.mx/Inclusión/BasesDeDatos/Base_202603.xlsx" in lista
    assert r.elegir_enlace(lista, r"Base_(\d{6})\.xlsx$") == lista[-1]
