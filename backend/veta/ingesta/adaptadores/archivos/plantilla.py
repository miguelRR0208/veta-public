"""Plantilla de captura de un conjunto M-06 (E6, sesión 3; IC-06): un xlsx generado de su `esquema_esperado`.

- Hoja de captura (la del esquema o «Captura»): las columnas que lee el procesador genérico, con la clave
  territorial ya escrita para cada entidad o municipio de `VETA_ENTIDADES` (del Marco Geoestadístico vigente)
  y una columna «Territorio» de apoyo. Las columnas numéricas validan su rango al capturar.
- Hoja «Instrucciones»: cada columna con su tipo y su regla, y cómo entra el archivo (carpeta de entrada y
  ficha, como un archivo aportado; M-08).

El archivo capturado lo procesa el mismo procesador genérico: no hay una regla distinta para lo capturado.
"""

import io
from collections.abc import Sequence

from openpyxl import Workbook
from openpyxl.worksheet.datavalidation import DataValidation

from veta.ingesta.dominio.tabular import EsquemaTabular, celdas_de_clave

from ..orm.plata import Carga
from ..orm.plata_mg2025 import EntidadMg2025, MunicipioMg2025

HOJA_CAPTURA = "Captura"
COLUMNA_TERRITORIO = "Territorio"
FILAS_EN_BLANCO = 200


def territorios_vigentes(nivel: str, entidades: Sequence[str]) -> list[tuple[str, str]]:
    """(cvegeo, nombre) del Marco Geoestadístico de la carga vigente, o vacío si no está cargado."""
    vigentes = Carga.objects.filter(vigente=True).values("pk")
    filas: list[tuple[str, str]]
    if nivel == "entidad":
        filas = list(EntidadMg2025.objects.filter(carga__in=vigentes).values_list("cvegeo", "nomgeo"))
    elif nivel == "municipio":
        filas = list(MunicipioMg2025.objects.filter(carga__in=vigentes).values_list("cvegeo", "nomgeo"))
    else:
        return []
    filas.sort()
    return [(c, n) for c, n in filas if c[:2] in set(entidades)]


def _regla(columna_minimo: object, columna_maximo: object) -> str:
    if columna_minimo is not None and columna_maximo is not None:
        return f"de {columna_minimo} a {columna_maximo}"
    if columna_minimo is not None:
        return f"mayor o igual que {columna_minimo}"
    if columna_maximo is not None:
        return f"menor o igual que {columna_maximo}"
    return "sin rango"


def generar_plantilla(
    esquema: EsquemaTabular, nombre_conjunto: str, territorios: Sequence[tuple[str, str]]
) -> bytes:
    libro = Workbook()
    hoja = libro.active
    hoja.title = esquema.hoja or HOJA_CAPTURA
    claves = (
        [esquema.clave.columna_entidad, esquema.clave.columna]
        if esquema.clave.columna_entidad
        else [esquema.clave.columna]
    )
    encabezado = [c for c in claves if c] + [COLUMNA_TERRITORIO] + list(esquema.dimensiones)
    encabezado += [c.nombre for c in esquema.columnas if c.nombre not in encabezado]
    hoja.append(encabezado)
    for cvegeo, nombre in territorios:
        celdas = celdas_de_clave(esquema, cvegeo)
        hoja.append([celdas.get(c, "") for c in encabezado[: len(claves)]] + [nombre])
    ultima = max(len(territorios), FILAS_EN_BLANCO) + 1
    for indice, nombre_columna in enumerate(encabezado, start=1):
        columna = next((c for c in esquema.columnas if c.nombre == nombre_columna), None)
        if columna is None or columna.tipo != "numero":
            continue
        letra = hoja.cell(row=1, column=indice).column_letter
        validacion = DataValidation(
            type="decimal",
            operator="between",
            formula1=str(columna.minimo if columna.minimo is not None else -(10**15)),
            formula2=str(columna.maximo if columna.maximo is not None else 10**15),
            allow_blank=True,
            showErrorMessage=True,
            error=f"«{nombre_columna}»: número {_regla(columna.minimo, columna.maximo)}",
        )
        validacion.add(f"{letra}2:{letra}{ultima}")
        hoja.add_data_validation(validacion)

    instrucciones = libro.create_sheet("Instrucciones")
    instrucciones.append(["Columna", "Tipo", "Regla"])
    for nombre in claves:
        if nombre:
            instrucciones.append([nombre, "clave", f"clave de {esquema.clave.nivel}; ya viene escrita"])
    instrucciones.append([COLUMNA_TERRITORIO, "apoyo", "solo para leer; no se procesa"])
    for d in esquema.dimensiones:
        instrucciones.append([d, "texto", "identifica la fila junto con la clave"])
    for c in esquema.columnas:
        obligatoria = "obligatoria" if c.obligatoria else "opcional"
        regla = _regla(c.minimo, c.maximo) if c.tipo == "numero" else "texto libre"
        instrucciones.append([c.nombre, c.tipo, f"{regla}; columna {obligatoria}"])
    instrucciones.append([])
    instrucciones.append(
        [
            "Entrega",
            "archivo aportado",
            f"Guarda el archivo en la carpeta de entrada; llena su ficha en el panel con el conjunto "
            f"«{nombre_conjunto}». No escribas datos de personas (R4).",
        ]
    )
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
