"""Unidad: encabezados de libros de Excel para el filtro RT-13 (E3: cómputos del IEEZ y lista nominal).

Los libros se arman aquí con datos inventados y la misma forma que los originales: el título arriba y el
encabezado en la fila 2, 3 o 4, con saltos de línea dentro de algunos nombres.
"""

from pathlib import Path

import openpyxl
import pytest

from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.archivos.xlsx import fila_de_encabezado, hojas
from veta.ingesta.puertos.bronce import FormatoNoAdmitido


def _libro(ruta: Path, hojas_: dict[str, list[list[object]]]) -> Path:
    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    for nombre, filas in hojas_.items():
        hoja = libro.create_sheet(nombre)
        for fila in filas:
            hoja.append(fila)
    libro.save(ruta)
    return ruta


def test_encabezado_debajo_del_titulo_en_cada_hoja(tmp_path: Path) -> None:
    ruta = _libro(
        tmp_path / "computos.xlsx",
        {
            "COMP_GOB": [["CÓMPUTO DE LA ELECCIÓN"], ["SECCION", "TIPO_CASILLA", "PAN"], [101, "B", 7]],
            "DIPUTACIONES": [
                ["CÓMPUTOS DISTRITALES"],
                ["PROCESO ELECTORAL LOCAL 2023-2024"],
                [None],
                ["DISTRITO", "SECCIÓN", "LISTA\nNOMINAL", " PVEM_MORENA "],
                ["ZACATECAS I", 1820, 681, 3],
            ],
        },
    )
    assert LectorEncabezadosArchivo().encabezados(ruta) == {
        "COMP_GOB": ["SECCION", "TIPO_CASILLA", "PAN"],
        "DIPUTACIONES": ["DISTRITO", "SECCIÓN", "LISTA NOMINAL", "PVEM_MORENA"],
    }


def test_las_filas_siguen_al_encabezado_con_su_numero_de_excel(tmp_path: Path) -> None:
    ruta = _libro(
        tmp_path / "c.xlsx", {"H": [["Título"], ["A", "B", "C"], [1, 2, 3], [None, None, None], [4, 5, 6]]}
    )
    (hoja,) = list(_leidas(ruta))
    assert hoja == ("H", 2, [(3, (1, 2, 3)), (4, (None, None, None)), (5, (4, 5, 6))])


def _leidas(ruta: Path) -> list[tuple[str, int, list[tuple[int, tuple[object, ...]]]]]:
    return [(h.nombre, h.fila_encabezado, list(h.filas)) for h in hojas(ruta)]


def test_una_hoja_sin_encabezado_detiene_la_lectura(tmp_path: Path) -> None:
    ruta = _libro(tmp_path / "c.xlsx", {"Notas": [["Solo una nota"], [1, 2, 3]]})
    with pytest.raises(FormatoNoAdmitido, match="Notas"):
        LectorEncabezadosArchivo().encabezados(ruta)


def test_un_archivo_que_no_es_xlsx(tmp_path: Path) -> None:
    ruta = tmp_path / "falso.xlsx"
    ruta.write_bytes(b"no soy un libro")
    with pytest.raises(FormatoNoAdmitido, match="xlsx"):
        LectorEncabezadosArchivo().encabezados(ruta)


@pytest.mark.parametrize(
    ("filas", "esperado"),
    [
        ([["Título"], ["A", "B", "C"]], 1),
        ([["A", "B", "C"]], 0),
        ([["Título", None, None], [None], ["A", "B"], ["A", "B", "C"]], 3),
        # Una fila de datos (con números) no es encabezado.
        ([["Título"], [1, "B", "C"]], None),
        ([], None),
    ],
)
def test_fila_de_encabezado(filas: list[list[object]], esperado: int | None) -> None:
    assert fila_de_encabezado(filas) == esperado


def test_encabezado_con_fechas_como_nombres_de_columna() -> None:
    from datetime import datetime

    from veta.ingesta.adaptadores.archivos.xlsx import colapsar, fila_de_encabezado

    filas = [
        ("CVE_ENT", "CVE_MUN", "NOMBRE_MUN", datetime(2003, 1, 31), datetime(2003, 2, 28)),
        ("32", "010", "Fresnillo", "D0", "D1"),
    ]
    assert fila_de_encabezado(filas) == 0
    assert [colapsar(c) for c in filas[0]][3:] == ["2003-01-31", "2003-02-28"]
    assert (
        fila_de_encabezado([(datetime(2003, 1, 31), datetime(2003, 2, 28), datetime(2003, 3, 31), "A")])
        is None
    )


# Memoria Estadística del IMSS (E13): la hoja I.2 nombra sus columnas con años escritos como números, después
# del título y con una fila vacía antes de los datos. La I.1 trae además una fila de subtítulos solo de texto.
_IMSS_I2: list[list[object]] = [
    [None],
    ["Cuadro No. I.2"],
    ["Puestos de trabajo afiliados por entidad"],
    ["OOAD", 2023, 2024, 2025],
    [None],
    ["Nacional"],
    [None, 1000, 1100, 1200],
    ["  Entidad A", 300, 310, 320],
]
_IMSS_I1: list[list[object]] = [
    [None],
    ["Cuadro No. I.1"],
    ["Puestos de trabajo afiliados por subdelegación"],
    ["OOAD", 2024, None, 2025, None],
    [None, "Puestos", "Puestos eventuales", "Puestos", "Puestos eventuales"],
    ["Total", 1000, 90, 1100, 95],
]


def test_anios_como_nombres_de_columna_solo_si_se_admiten() -> None:
    assert fila_de_encabezado(_IMSS_I2) is None
    assert fila_de_encabezado(_IMSS_I2, admite_anios=True) == 3


def test_la_regla_de_anios_no_cambia_un_encabezado_de_texto_que_ya_se_detectaba() -> None:
    # Va después de la regla estricta: si hay fila solo de texto (los subtítulos de I.1), esa sigue siendo
    # el encabezado aunque arriba haya una fila de años.
    assert fila_de_encabezado(_IMSS_I1) == 4
    assert fila_de_encabezado(_IMSS_I1, admite_anios=True) == 4


@pytest.mark.parametrize(
    "fila",
    [
        # Filas de datos que no deben tomarse por encabezado aunque se admitan años.
        ["Zacatecas", 180000, 150000],
        ["Zacatecas", 2010, 2005, 2020],  # cantidades en el rango de años, pero no en orden creciente
        ["Zacatecas", 2010, 2010, 2020],  # repetidas
        ["Zacatecas", 2010.0, 2011.0, 2012.0],  # decimales
        ["Zacatecas", "Fresnillo", 2010],  # un solo año
        [2010, 2011, 2012],  # sin ninguna celda de texto
        ["Zacatecas", 2010, 2011, 150000],  # un número que no es año
        ["Zacatecas", 1850, 1851, 1852],  # fuera del rango de años
        ["Zacatecas", True, 2011, 2012],  # booleano
    ],
)
def test_una_fila_de_datos_no_es_encabezado_aunque_se_admitan_anios(fila: list[object]) -> None:
    assert fila_de_encabezado([["Título"], fila], admite_anios=True) is None


def test_los_anios_se_escriben_como_texto(tmp_path: Path) -> None:
    ruta = _libro(tmp_path / "imss.xlsx", {"Índice": [["Sin tabla"]], "I.1": _IMSS_I1, "I.2": _IMSS_I2})
    assert LectorEncabezadosArchivo().encabezados(ruta, ("I.1", "I.2")) == {
        "I.1": ["Puestos", "Puestos eventuales", "Puestos", "Puestos eventuales"],
        "I.2": ["OOAD", "2023", "2024", "2025"],
    }


def test_sin_hojas_declaradas_no_se_admiten_anios(tmp_path: Path) -> None:
    # Sin `solo` nadie revisó la hoja: un encabezado de años no basta para dejarla entrar.
    ruta = _libro(tmp_path / "imss.xlsx", {"I.2": _IMSS_I2})
    with pytest.raises(FormatoNoAdmitido, match=r"«I\.2»"):
        LectorEncabezadosArchivo().encabezados(ruta)
