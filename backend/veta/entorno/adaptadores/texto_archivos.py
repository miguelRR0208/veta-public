"""Texto de los documentos propios: PDF (pdfplumber, como E6), texto plano y docx (biblioteca estándar).

No hay OCR: un PDF escaneado no tiene texto y se rechaza con ese motivo. El texto sale tal cual; la limpieza y
la anonimización al ingresar (ADR-033) las hace después el caso de uso, igual que con la prensa.
"""

import io
import zipfile
from xml.etree import ElementTree

import pdfplumber

from veta.entorno.dominio.archivos import ArchivoInvalido, extension
from veta.entorno.dominio.propuestas_encuesta import TablaPdf

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MAX_XML = 50 * 1024 * 1024  # bytes de document.xml ya descomprimido (defensa contra archivos inflados)


def texto_txt(contenido: bytes) -> str:
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenido.decode("cp1252", errors="replace")


def texto_pdf(contenido: bytes) -> str:
    try:
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            return "\n\n".join((pagina.extract_text() or "").strip() for pagina in pdf.pages).strip()
    except Exception as error:
        raise ArchivoInvalido(["archivo: el PDF no se pudo leer (dañado o protegido)"]) from error


def paginas_pdf(contenido: bytes) -> list[str]:
    """El texto de cada página (E8, estudios de encuesta, IC-05). Una página escaneada sale vacía."""
    try:
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            return [(pagina.extract_text() or "").strip() for pagina in pdf.pages]
    except Exception as error:
        raise ArchivoInvalido(["archivo: el PDF no se pudo leer (dañado o protegido)"]) from error


def tablas_pdf(contenido: bytes) -> list[TablaPdf]:
    """Las tablas de cada página con su número (E8, propuestas de números del estudio). Celdas como texto."""
    tablas: list[TablaPdf] = []
    try:
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            for numero, pagina in enumerate(pdf.pages, start=1):
                indice = 0
                for cruda in pagina.extract_tables():
                    celdas = tuple(
                        tuple(" ".join((c or "").split()) for c in fila)
                        for fila in cruda
                        if any((c or "").strip() for c in fila)
                    )
                    if len(celdas) < 2:  # sin encabezado y al menos una fila no es una tabla de datos
                        continue
                    indice += 1
                    tablas.append(TablaPdf(numero, indice, celdas))
    except Exception as error:
        raise ArchivoInvalido(["archivo: el PDF no se pudo leer (dañado o protegido)"]) from error
    return tablas


class LectorPdfplumber:
    """Adaptador del puerto `LectorPdf` de las propuestas (E8, sesión 6). El OCR va en `ocr.py`."""

    def paginas(self, contenido: bytes) -> list[str]:
        return paginas_pdf(contenido)

    def tablas(self, contenido: bytes) -> list[TablaPdf]:
        return tablas_pdf(contenido)


def texto_docx(contenido: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > _MAX_XML:
                raise ArchivoInvalido(["archivo: el docx es demasiado grande al descomprimirse"])
            raiz = ElementTree.fromstring(z.read(info))  # noqa: S314  docx propio; sin entidades externas en ElementTree
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as error:
        raise ArchivoInvalido(["archivo: el docx no se pudo leer"]) from error
    parrafos: list[str] = []
    for p in raiz.iter(f"{_W}p"):
        partes: list[str] = []
        for nodo in p.iter():
            if nodo.tag == f"{_W}t" and nodo.text:
                partes.append(nodo.text)
            elif nodo.tag == f"{_W}tab":
                partes.append("\t")
            elif nodo.tag in (f"{_W}br", f"{_W}cr"):
                partes.append("\n")
        parrafos.append("".join(partes).strip())
    return "\n\n".join(x for x in parrafos if x)


class ExtractorArchivos:
    def extraer(self, nombre: str, contenido: bytes) -> str:
        ext = extension(nombre)
        if ext == "pdf":
            texto = texto_pdf(contenido)
            if not texto.strip():
                raise ArchivoInvalido(["archivo: el PDF no tiene texto (parece escaneado); VETA no hace OCR"])
        elif ext == "docx":
            texto = texto_docx(contenido)
        elif ext == "txt":
            texto = texto_txt(contenido)
        else:
            raise ArchivoInvalido([f"archivo: «{ext}» no es un documento"])
        if not texto.strip():
            raise ArchivoInvalido(["archivo: el documento no tiene texto"])
        return texto
