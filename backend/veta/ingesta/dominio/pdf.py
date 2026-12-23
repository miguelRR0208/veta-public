"""Tablas extraídas de un PDF (M-05, IC-05): de celdas a encabezado y filas, con su origen.

Cada tabla guarda su página y su número dentro de la página. **Ningún número de un PDF pasa a plata sin
revisión humana (R7):** la tabla nace `pendiente`; solo las `aprobadas` por una persona las lee el procesador.
El encabezado de la tabla pasa por el filtro RT-13: una columna de dato personal absoluto la descarta sola.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from .filtro import Sensibilidad, clasificar_columna

ESTADO_PENDIENTE = "pendiente"
ESTADO_APROBADA = "aprobada"
ESTADO_DESCARTADA = "descartada"
FILA_PDF = 1000  # fila de origen = (página × 100 + tabla) × 1000 + fila: única dentro de la versión


@dataclass(frozen=True)
class TablaExtraida:
    pagina: int  # desde 1
    indice: int  # desde 1, dentro de la página
    celdas: list[list[str]]


def colapsar_texto(valor: object | None) -> str:
    return " ".join(str(valor).split()) if valor is not None else ""


def normalizar_celdas(crudas: Sequence[Sequence[object | None]]) -> list[list[str]]:
    """Celdas como texto (sin saltos de línea repetidos); las filas vacías se quitan."""
    filas = [[colapsar_texto(c) for c in fila] for fila in crudas]
    return [f for f in filas if any(f)]


def encabezado_y_filas(
    celdas: Sequence[Sequence[str]], filas_encabezado: int
) -> tuple[list[str], list[list[str]]]:
    """Une las primeras `filas_encabezado` filas columna por columna (encabezados de varias líneas)."""
    if filas_encabezado < 1 or filas_encabezado > len(celdas):
        raise ValueError("las filas de encabezado deben estar entre 1 y el número de filas de la tabla")
    ancho = max(len(f) for f in celdas)
    partes = [[f[i] if i < len(f) else "" for f in celdas[:filas_encabezado]] for i in range(ancho)]
    encabezado = [" ".join(p for p in columna if p) for columna in partes]
    return encabezado, [list(f) + [""] * (ancho - len(f)) for f in celdas[filas_encabezado:]]


def columnas_personales(encabezado: Sequence[str]) -> list[str]:
    """Columnas del encabezado que son dato personal absoluto (CURP, RFC, correo, clave de elector)."""
    return [c for c in encabezado if clasificar_columna(c) is Sensibilidad.ABSOLUTA]


def fila_origen(pagina: int, indice: int, fila: int) -> int:
    """Número de fila de origen estable dentro de la versión: página, tabla y fila (desde 1)."""
    return (pagina * 100 + indice) * FILA_PDF + fila
