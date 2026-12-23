"""Traduce las fallas de un esquema de Pandera a incidencias RT-18 (Plan: un esquema de Pandera por conjunto).

- Columna que falta: `columna_faltante`, detiene el archivo.
- Valor que no cumple una revisión: `valor_imposible`, detiene su registro (la fila es el índice de la
  tabla, que cada procesador fija en el número de fila del original).
- Falla sin fila (revisión de la tabla completa): detiene el archivo.
"""

import math

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors

from veta.ingesta.dominio.reglas import COLUMNA_FALTANTE, VALOR_IMPOSIBLE, Accion, Alcance, Incidencia


def _vacio(valor: object) -> bool:
    return valor is None or (isinstance(valor, float) and math.isnan(valor))


def incidencias_de_pandera(esquema: pa.DataFrameSchema, tabla: pd.DataFrame) -> list[Incidencia]:
    try:
        esquema.validate(tabla, lazy=True)
    except SchemaErrors as errores:
        fallas = errores.failure_cases
    else:
        return []
    incidencias: list[Incidencia] = []
    for falla in fallas.to_dict("records"):
        revision = str(falla.get("check") or "")
        columna = None if _vacio(falla.get("column")) else str(falla["column"])
        caso = falla.get("failure_case")
        indice = falla.get("index")
        if revision == "column_in_dataframe":
            nombre = str(caso)
            incidencias.append(
                Incidencia(
                    COLUMNA_FALTANTE,
                    Accion.DETENER,
                    Alcance.ARCHIVO,
                    None,
                    nombre,
                    None,
                    f"Falta la columna «{nombre}»",
                    None,
                    None,
                )
            )
        elif not _vacio(indice):
            incidencias.append(
                Incidencia(
                    VALOR_IMPOSIBLE,
                    Accion.DETENER,
                    Alcance.REGISTRO,
                    int(indice),
                    columna,
                    None if _vacio(caso) else str(caso),
                    f"«{columna}» no cumple: {revision}",
                    revision,
                    None,
                )
            )
        else:
            incidencias.append(
                Incidencia(
                    VALOR_IMPOSIBLE,
                    Accion.DETENER,
                    Alcance.ARCHIVO,
                    None,
                    columna,
                    None,
                    f"La tabla no cumple: {revision}",
                    revision,
                    None,
                )
            )
    return incidencias
