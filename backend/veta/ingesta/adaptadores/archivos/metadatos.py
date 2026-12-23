"""Lee los metadatos de un paquete de la carpeta de entrada (ZIP del INEGI) para prellenar su ficha (M-08).

Busca dentro del ZIP los miembros de metadatos (`.txt` primero, luego `.xml`; el primero que dé algo) sin
descomprimir a disco y con tope de tamaño. Decodifica según su marca de orden de bytes (UTF-16) y, si no la
trae, UTF-8 o cp1252.
"""

import zipfile
from pathlib import Path

from veta.ingesta.dominio.metadatos import de_texto, de_xml

MAX_BYTES = 2 * 1024 * 1024


def _decodificar(crudo: bytes) -> str:
    if crudo.startswith((b"\xff\xfe", b"\xfe\xff")):
        return crudo.decode("utf-16")
    for codificacion in ("utf-8-sig", "cp1252"):
        try:
            return crudo.decode(codificacion)
        except UnicodeDecodeError:
            continue
    return ""


def metadatos_de_paquete(ruta: Path) -> dict[str, str]:
    if ruta.suffix.lower() != ".zip" or not ruta.is_file():
        return {}
    try:
        with zipfile.ZipFile(ruta) as paquete:
            miembros = sorted(
                (
                    i
                    for i in paquete.infolist()
                    if "metadato" in i.filename.lower()
                    and i.filename.lower().endswith((".txt", ".xml"))
                    and i.file_size <= MAX_BYTES
                ),
                key=lambda i: (not i.filename.lower().endswith(".txt"), i.filename),
            )
            for info in miembros:
                texto = _decodificar(paquete.read(info))
                datos = de_texto(texto) if info.filename.lower().endswith(".txt") else de_xml(texto)
                if datos:
                    return datos
    except (zipfile.BadZipFile, OSError):
        return {}
    return {}
