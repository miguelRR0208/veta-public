"""Tablas de los entregables en CSV y Excel con pandas (IC-17; E5, sesión 3).

La marca de uso interno, el destinatario y las fuentes van arriba de la tabla (RT-08, decisión del 5 nov):
en el CSV, una línea por dato y una en blanco antes de la tabla; en Excel, arriba de la hoja «Datos» y en la
hoja «Acerca de». Ningún texto que empiece con =, +, - o @ se escribe como fórmula (inyección en hojas de
cálculo); en Excel los números van como números.
"""

import csv
import io
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

import pandas as pd
from openpyxl.styles import Font

from veta.entregables.dominio.entregable import Tabla

_PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")


def _numero(texto: str) -> int | float | None:
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        return None
    if not valor.is_finite():
        return None
    return int(valor) if valor == valor.to_integral_value() else float(valor)


def celda(valor: object, *, numeros: bool) -> object:
    if not isinstance(valor, str):
        return valor
    if numeros and (n := _numero(valor)) is not None:
        return n
    if valor.startswith(_PELIGROSOS) and _numero(valor) is None:
        return "'" + valor
    return valor


class TabuladorPandas:
    def tabular(
        self, tabla: Tabla, *, formato: str, encabezado: tuple[str, ...], acerca: Mapping[str, str]
    ) -> bytes:
        if formato == "csv":
            return self._csv(tabla, encabezado)
        if formato == "xlsx":
            return self._xlsx(tabla, encabezado, acerca)
        raise ValueError(f"Formato de tabla desconocido: {formato}")

    def _csv(self, tabla: Tabla, encabezado: tuple[str, ...]) -> bytes:
        salida = io.StringIO()
        escritor = csv.writer(salida, lineterminator="\n")
        for linea in encabezado:
            escritor.writerow([celda(linea, numeros=False)])
        escritor.writerow([])
        filas = [[celda(v, numeros=False) for v in fila] for fila in tabla.filas]
        pd.DataFrame(filas, columns=list(tabla.columnas)).to_csv(salida, index=False, lineterminator="\n")
        return salida.getvalue().encode("utf-8-sig")  # con BOM: Excel lo abre con acentos

    def _xlsx(self, tabla: Tabla, encabezado: tuple[str, ...], acerca: Mapping[str, str]) -> bytes:
        salida = io.BytesIO()
        filas = [[celda(v, numeros=True) for v in fila] for fila in tabla.filas]
        datos = pd.DataFrame(filas, columns=list(tabla.columnas))
        notas = pd.DataFrame(
            [[k, celda(v, numeros=False)] for k, v in acerca.items()], columns=["Dato", "Valor"]
        )
        with pd.ExcelWriter(salida, engine="openpyxl") as libro:
            datos.to_excel(libro, sheet_name="Datos", index=False, startrow=len(encabezado) + 1)
            notas.to_excel(libro, sheet_name="Acerca de", index=False)
            hoja = libro.sheets["Datos"]
            for i, linea in enumerate(encabezado, start=1):
                hoja.cell(row=i, column=1, value=celda(linea, numeros=False))
            hoja.cell(row=1, column=1).font = Font(bold=True)
        return salida.getvalue()
