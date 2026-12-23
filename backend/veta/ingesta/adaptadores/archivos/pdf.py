"""Extracción de tablas de un PDF con pdfplumber (M-05, IC-05). Sin OCR: un PDF escaneado no trae tablas.

Cada tabla sale con su página (desde 1) y su número dentro de la página. Las celdas se guardan como texto;
la conversión a número la hace el procesador genérico después de la revisión humana (R7).
"""

from pathlib import Path

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError

from veta.ingesta.dominio.pdf import TablaExtraida, normalizar_celdas
from veta.ingesta.puertos.bronce import FormatoNoAdmitido

MAX_PAGINAS = 500


class ExtractorPdfplumber:
    def extraer(self, ruta: Path) -> list[TablaExtraida]:
        tablas: list[TablaExtraida] = []
        try:
            with pdfplumber.open(ruta) as documento:
                if len(documento.pages) > MAX_PAGINAS:
                    raise FormatoNoAdmitido(f"«{ruta.name}» pasa de {MAX_PAGINAS} páginas")
                for numero, pagina in enumerate(documento.pages, start=1):
                    indice = 0
                    for cruda in pagina.extract_tables():
                        celdas = normalizar_celdas(cruda)
                        if len(celdas) < 2:  # sin al menos encabezado y una fila no es una tabla de datos
                            continue
                        indice += 1
                        tablas.append(TablaExtraida(numero, indice, celdas))
                    pagina.close()
        except PDFSyntaxError as error:
            raise FormatoNoAdmitido(f"«{ruta.name}» no es un PDF válido") from error
        return tablas
