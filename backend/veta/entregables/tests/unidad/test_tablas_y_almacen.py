"""Unidad: CSV, Excel y archivos de los entregables (E5, sesión 3; RT-08, IC-17).

- La marca, el destinatario y las fuentes van arriba de la tabla; en Excel también en «Acerca de».
- Nada se escribe como fórmula (inyección en hojas de cálculo); en Excel los números van como números.
- El almacén escribe por campaña, sin salirse de su carpeta.
"""

import csv
import io
from pathlib import Path

import pytest
from openpyxl import load_workbook

from veta.entregables.adaptadores.almacen import AlmacenArchivos, RutaFuera
from veta.entregables.adaptadores.tablas import TabuladorPandas, celda
from veta.entregables.dominio.entregable import Tabla

TABLA = Tabla(
    ("Clave INEGI", "Municipio", "Margen (votos)"),
    (("32010", "Fresnillo", "350"), ("32056", '=HIPERVINCULO("x")', "-80"), ("32017", "Guadalupe", None)),
)
ENCABEZADO = (
    "USO INTERNO · Campaña A · 5 de noviembre de 2026",
    "Para: Equipo",
    "Fuentes: IEEZ · Cómputos 2024",
)
ACERCA = {"Marca": ENCABEZADO[0], "Destinatario": "+Equipo"}


@pytest.mark.parametrize(
    ("valor", "numeros", "esperado"),
    [
        ("=1+1", False, "'=1+1"),
        ("@SUMA(A1)", False, "'@SUMA(A1)"),
        ("-80", False, "-80"),  # un número negativo no es fórmula
        ("-80", True, -80),
        ("12.5", True, 12.5),
        ("32010", True, 32010),
        ("Fresnillo", True, "Fresnillo"),
        (None, True, None),
    ],
)
def test_celda(valor: object, numeros: bool, esperado: object) -> None:
    assert celda(valor, numeros=numeros) == esperado


def test_csv_con_marca_arriba_y_la_tabla_despues_de_una_linea_en_blanco() -> None:
    contenido = TabuladorPandas().tabular(TABLA, formato="csv", encabezado=ENCABEZADO, acerca=ACERCA)
    assert contenido.startswith(b"\xef\xbb\xbf")
    filas = list(csv.reader(io.StringIO(contenido.decode("utf-8-sig"))))
    assert [f[0] for f in filas[: len(ENCABEZADO)]] == list(ENCABEZADO)
    assert filas[len(ENCABEZADO)] == []
    tabla = filas[len(ENCABEZADO) + 1 :]
    assert tabla[0] == list(TABLA.columnas)
    assert len(tabla) == len(TABLA.filas) + 1
    assert tabla[2][1].startswith("'=")


def test_excel_con_marca_hoja_acerca_de_y_numeros() -> None:
    contenido = TabuladorPandas().tabular(TABLA, formato="xlsx", encabezado=ENCABEZADO, acerca=ACERCA)
    libro = load_workbook(io.BytesIO(contenido))
    assert libro.sheetnames == ["Datos", "Acerca de"]
    datos = libro["Datos"]
    assert [datos.cell(row=i, column=1).value for i in range(1, len(ENCABEZADO) + 1)] == list(ENCABEZADO)
    inicio = len(ENCABEZADO) + 2
    assert [c.value for c in datos[inicio]] == list(TABLA.columnas)
    assert datos.cell(row=inicio + 1, column=3).value == 350
    assert datos.cell(row=inicio + 2, column=2).value.startswith("'=")
    assert datos.cell(row=inicio + 2, column=2).data_type == "s"
    acerca = {f[0].value: f[1].value for f in libro["Acerca de"].iter_rows(min_row=2)}
    assert acerca == {"Marca": ENCABEZADO[0], "Destinatario": "'+Equipo"}


def test_almacen_por_campana_sin_salirse(tmp_path: Path) -> None:
    almacen = AlmacenArchivos(tmp_path)
    ruta = almacen.guardar(7, "../../veta-x.pdf", b"%PDF-")
    assert ruta == "7/veta-x.pdf"
    assert (tmp_path / ruta).read_bytes() == b"%PDF-"
    assert not list(tmp_path.rglob("*.parcial"))
    with pytest.raises(RutaFuera):
        almacen.ruta("../fuera.pdf")
    almacen.borrar(ruta)
    assert not (tmp_path / ruta).exists()
