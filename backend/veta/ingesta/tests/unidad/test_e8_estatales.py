"""E8, sesión 3: lectura del PIBE (valor agregado a precios corrientes y participación de la minería) y
del cuadro I.1 del IMSS. Datos sintéticos; con `VETA_DATOS_PUBLICOS`, también los archivos reales (los
esperados se calculan del archivo, no se escriben a mano).
"""

import csv
import io
import os
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest

from veta.ingesta.dominio.estatales import ArchivoInvalido, leer_imss, leer_pibe, nombre_pibe

TOTAL = "Millones de pesos|B.1bV---Valor agregado bruto|Actividad económica total  <C1>"
MINERIA = "Millones de pesos|B.1bV---Valor agregado bruto|Actividad económica total  |Actividades secundarias|21---Minería<C1>"  # noqa: E501
CONSTANTE = "Millones de pesos a precios de 2018|B.1bV---Valor agregado bruto|Actividad económica total  <C1>"


def _pibe(filas: list[list[str]]) -> str:
    salida = io.StringIO()
    csv.writer(salida, lineterminator="\n").writerows([["Descriptores", "2022<R>", "2023<P>"], *filas])
    return salida.getvalue()


def test_pibe_toma_precios_corrientes_y_calcula_la_participacion() -> None:
    datos = leer_pibe(_pibe([[CONSTANTE, "1", "1"], [TOTAL, "200", "400"], [MINERIA, "50", "NA"]]))
    por = {(d.anio, d.variable): d for d in datos}
    assert por[(2022, "vab_total")].valor == Decimal(200) and por[(2022, "vab_total")].marca == "R"
    esperado = (Decimal(50) / Decimal(200) * 100).quantize(Decimal("0.000001"))
    assert por[(2022, "participacion_mineria")].valor == esperado
    assert (2023, "vab_mineria") not in por and (
        2023,
        "participacion_mineria",
    ) not in por  # NA: no se inventa
    assert por[(2023, "vab_total")].marca == "P"


@pytest.mark.parametrize(
    ("filas", "mensaje"),
    [
        ([[TOTAL, "1", "1"]], "No están"),
        ([[TOTAL, "1", "1"], [TOTAL, "1", "1"], [MINERIA, "1", "1"]], "dos veces"),
        ([[TOTAL, "x", "1"], [MINERIA, "1", "1"]], "no es número"),
    ],
)
def test_pibe_invalido_se_detiene(filas: list[list[str]], mensaje: str) -> None:
    with pytest.raises(ArchivoInvalido, match=mensaje):
        leer_pibe(_pibe(filas))


def test_nombre_del_archivo_de_la_entidad() -> None:
    assert nombre_pibe("32").search("conjunto_de_datos/conjunto_de_datos_pibe_entidad_zac2023_p.csv")
    assert not nombre_pibe("32").search("conjunto_de_datos_pibe_actividad_212023_p.csv")
    with pytest.raises(ArchivoInvalido, match="abreviatura"):
        nombre_pibe("99")


def _i1(total_2025: int) -> list[tuple[object, ...]]:
    return [
        ("Cuadro No. I.1",),
        ("OOAD", "2024", None, None, None, None, "2025", None, None, None, None),
        ("Total", 10, 7, 2, 1, None, 20, 15, 4, 1, None),
        # 2025: «permanentes» trae solo los urbanos, como en la Memoria 2025; el total sí es completo.
        ("Zacatecas", 100, 90, 9, 1, None, total_2025, 100, 15, 3, None),
        ("   Zacatecas", 60, 55, 4, 1, None, 70, 60, 9, 1, None),  # subdelegación: no es la entidad
    ]


I2 = [
    ("Cuadro No. I.2",),
    ("OOAD", "2023", "2024", "2025"),
    ("Nacional",),
    ("     Zacatecas", 95, 100, 120),
]


def test_imss_toma_el_total_de_la_entidad_y_lo_controla_con_el_i2() -> None:
    datos = leer_imss(_i1(120), I2, "32")
    assert [(d.anio, d.valor, d.diferencia_control) for d in datos] == [
        (2024, Decimal(100), None),
        (2025, Decimal(120), None),  # no se marca aunque el desglose del I.1 no sume
    ]
    distinto = leer_imss(_i1(121), I2, "32")[-1]
    assert (distinto.valor, distinto.diferencia_control) == (
        Decimal(121),
        Decimal(1),
    )  # pasa con su diferencia
    with pytest.raises(ArchivoInvalido, match="OOAD"):
        leer_imss([("Zacatecas", 1)], I2, "32")
    with pytest.raises(ArchivoInvalido, match=r"I\.2"):
        leer_imss(_i1(120), [("OOAD", "2025")], "32")


DATOS = Path(os.environ.get("VETA_DATOS_PUBLICOS", "/no-existe"))
ZIP_PIBE = DATOS / "inegi/pibe_2023/original/pibe_datos_abiertos_csv.zip"
XLSX_IMSS = DATOS / "imss/memoria_estadistica_2025/original/01-Asegurados.xlsx"


@pytest.mark.skipif(not ZIP_PIBE.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_pibe_real_participacion_igual_al_cociente_del_archivo() -> None:
    with zipfile.ZipFile(ZIP_PIBE) as z:
        miembro = next(n for n in z.namelist() if nombre_pibe("32").search(n))
        texto = z.read(miembro).decode("utf-8-sig")
    datos = leer_pibe(texto)
    filas = {f[0]: f for f in csv.reader(io.StringIO(texto))}
    anios = next(iter(csv.reader(io.StringIO(texto))))[1:]
    por = {(d.anio, d.variable): d.valor for d in datos}
    for i, celda in enumerate(anios, start=1):
        anio = int(celda[:4])
        total, mineria = Decimal(filas[TOTAL][i]), Decimal(filas[MINERIA][i])
        assert por[(anio, "participacion_mineria")] == (mineria / total * 100).quantize(Decimal("0.000001"))


@pytest.mark.skipif(not XLSX_IMSS.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_imss_real_trae_un_total_por_anio() -> None:
    import openpyxl

    libro = openpyxl.load_workbook(XLSX_IMSS, read_only=True, data_only=True)
    i1, i2 = (list(libro[h].iter_rows(values_only=True)) for h in ("I.1", "I.2"))
    datos = leer_imss(i1, i2, "32")
    anios = [d.anio for d in datos]
    assert anios == sorted(anios) and len(anios) == len(set(anios)) and anios[-1] == 2025
    assert [d.anio for d in datos if d.diferencia_control is not None] == []  # el I.1 y el I.2 coinciden
