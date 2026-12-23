"""Lectura de libros de Excel (xlsx) hoja por hoja, sin fórmulas (valores guardados) y sin cargar el libro
completo en memoria.

El encabezado no siempre está en la fila 1: el IEEZ pone arriba el título del cómputo (2021, encabezado en la
fila 2; 2024, en la 3 o en la 4 según la hoja). Se toma como encabezado la primera fila, dentro de las
primeras `FILAS_PARA_ENCABEZADO`, con al menos tres celdas de texto y las demás de texto o fecha (el Monitor
de Sequía nombra cada quincena con su fecha; se escribe AAAA-MM-DD). Solo en las hojas que un conjunto
declara (`solo`), y si ninguna fila cumple lo anterior, se admiten años como nombres de columna (ver
`fila_de_encabezado`; se escriben «2025»). Una hoja sin una fila así no tiene encabezado reconocible: sin
ver sus columnas no se puede saber si trae datos personales (RT-13).

Los nombres de columna se devuelven con los espacios y saltos de línea colapsados («LISTA\\nNOMINAL» →
«LISTA NOMINAL»), que es como se escriben en `campos_permitidos`.
"""

import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from veta.ingesta.puertos.bronce import FormatoNoAdmitido

FILAS_PARA_ENCABEZADO = 10
_MINIMO_DE_COLUMNAS = 3
_PRIMER_ANIO, _ULTIMO_ANIO = 1900, 2100


def colapsar(valor: object) -> str:
    if isinstance(valor, datetime):
        valor = valor.date()
    if isinstance(valor, date):
        return valor.isoformat()
    return " ".join(str(valor).split()) if valor is not None else ""


def _es_anio(celda: object) -> bool:
    return type(celda) is int and _PRIMER_ANIO <= celda <= _ULTIMO_ANIO  # `type` deja fuera a bool


def _es_encabezado(fila: Sequence[Any], admite_anios: bool) -> bool:
    llenas = [c for c in fila if c is not None and str(c).strip()]
    textos = [c for c in llenas if isinstance(c, str)]
    if not admite_anios:
        return len(textos) >= _MINIMO_DE_COLUMNAS and all(isinstance(c, str | date) for c in llenas)
    anios = [c for c in llenas if _es_anio(c)]
    return (
        bool(textos)
        and len(anios) >= 2
        and len(textos) + len(anios) >= _MINIMO_DE_COLUMNAS
        and all(isinstance(c, str | date) or _es_anio(c) for c in llenas)
        and all(a < b for a, b in pairwise(anios))
    )


def fila_de_encabezado(filas: Sequence[Sequence[Any]], admite_anios: bool = False) -> int | None:
    """Índice (desde 0) de la fila de encabezado entre las filas dadas, o None si no hay.

    Con `admite_anios` (solo hojas declaradas por el conjunto), si ninguna fila cumple la regla de texto se
    acepta una con al menos una celda de texto y dos o más años enteros en orden estrictamente creciente
    (la Memoria Estadística del IMSS nombra sus columnas «OOAD, 1997, 1998…»). Una fila de datos no suele
    cumplirlo: sus cantidades salen del rango de años o no van en orden.
    """
    primeras = filas[:FILAS_PARA_ENCABEZADO]
    for indice, fila in enumerate(primeras):
        if _es_encabezado(fila, admite_anios=False):
            return indice
    if admite_anios:
        for indice, fila in enumerate(primeras):
            if _es_encabezado(fila, admite_anios=True):
                return indice
    return None


@dataclass(frozen=True)
class Hoja:
    nombre: str
    encabezados: list[str]
    fila_encabezado: int  # número de fila en Excel (desde 1)
    filas: Iterator[tuple[int, tuple[Any, ...]]]  # (número de fila en Excel, valores), después del encabezado


def _abrir(ruta: Path) -> Any:
    try:
        return openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError) as error:
        raise FormatoNoAdmitido(f"«{ruta.name}» no es un libro de Excel (xlsx) válido") from error


def hojas(ruta: Path, solo: Sequence[str] = ()) -> Iterator[Hoja]:
    """Recorre las hojas del libro. Falla con FormatoNoAdmitido si una hoja no tiene encabezado legible.

    Con `solo` (E13), únicamente las hojas declaradas: las demás no se abren (un glosario o una gráfica
    no tienen encabezado y el procesador no las lee). Una hoja declarada que no está detiene el archivo.
    Solo en las hojas declaradas se admiten años como nombres de columna.
    """
    libro = _abrir(ruta)
    try:
        faltan = [h for h in solo if h not in libro.sheetnames]
        if faltan:
            raise FormatoNoAdmitido(f"«{ruta.name}» no trae las hojas declaradas: {', '.join(faltan)}")
        for hoja in libro.worksheets:
            if solo and hoja.title not in solo:
                continue
            filas = hoja.iter_rows(values_only=True)
            primeras: list[tuple[Any, ...]] = []
            for fila in filas:
                primeras.append(fila)
                if len(primeras) == FILAS_PARA_ENCABEZADO:
                    break
            indice = fila_de_encabezado(primeras, admite_anios=bool(solo))
            if indice is None:
                raise FormatoNoAdmitido(f"La hoja «{hoja.title}» no tiene un encabezado reconocible")
            encabezados = [colapsar(c) for c in primeras[indice]]
            yield Hoja(
                hoja.title, encabezados, indice + 1, _numeradas(primeras[indice + 1 :], indice + 2, filas)
            )
    finally:
        libro.close()


def _numeradas(
    ya_leidas: list[tuple[Any, ...]], primera: int, pendientes: Iterator[tuple[Any, ...]]
) -> Iterator[tuple[int, tuple[Any, ...]]]:
    """Las filas después del encabezado con su número de Excel, empezando en `primera`."""
    numero = primera
    for fila in ya_leidas:
        yield numero, fila
        numero += 1
    for fila in pendientes:
        yield numero, fila
        numero += 1


def encabezados_xlsx(ruta: Path, solo: Sequence[str] = ()) -> dict[str, list[str]]:
    """Solo los nombres de columna de cada hoja (o de las declaradas), sin leer sus filas (filtro RT-13)."""
    tablas = {hoja.nombre: [c for c in hoja.encabezados if c] for hoja in hojas(ruta, solo)}
    if not tablas:
        raise FormatoNoAdmitido(f"«{ruta.name}» no trae ninguna hoja")
    return tablas
