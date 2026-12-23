"""Lectura de un paquete ZIP de bronce (M-08): tablas CSV, textos y manifiesto.

Se lee sin descomprimir a disco y sin fiarse del paquete (ver `dominio/paquete.py`):
- cada nombre de miembro se revisa antes de leer nada;
- los tamaños tienen tope, tanto los declarados como los realmente descomprimidos;
- de cada tabla solo salen las columnas que el conjunto permite (RT-13): las demás se descartan sin quedar en
  ningún objeto que se entregue a otro módulo;
- una columna de dato personal absoluto (CURP, RFC, correo, clave de elector) rechaza todo el paquete aunque
  alguien la haya puesto en la lista de campos permitidos.

Los ZIP anidados y los formatos que no son CSV, TXT, JSON o MD se ignoran: no se abren ni se leen.
"""

import csv
import hashlib
import io
import zipfile
from collections.abc import Sequence
from pathlib import Path

from veta.ingesta.dominio.filtro import Sensibilidad, clasificar_columna
from veta.ingesta.dominio.paquete import (
    LIMITE_MIEMBRO,
    LIMITE_MIEMBROS,
    LIMITE_TOTAL,
    PaqueteInvalido,
    PaqueteLeido,
    clasificar_miembro,
    nombre_seguro,
    proyectar,
)


def _leer_acotado(archivo: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    """Lee un miembro sin pasar del tope aunque su encabezado mienta sobre su tamaño."""
    with archivo.open(info) as flujo:
        contenido = flujo.read(LIMITE_MIEMBRO + 1)
    if len(contenido) > LIMITE_MIEMBRO:
        raise PaqueteInvalido(f"«{info.filename}»: el tamaño descomprimido pasa del tope")
    return contenido


def _decodificar(nombre: str, contenido: bytes) -> str:
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise PaqueteInvalido(f"«{nombre}» no está en UTF-8") from error


def _filas(nombre: str, texto: str) -> list[dict[str, str]]:
    lector = csv.DictReader(io.StringIO(texto, newline=""))
    columnas = list(lector.fieldnames or [])
    if len(set(columnas)) != len(columnas):
        raise PaqueteInvalido(f"«{nombre}»: hay una columna repetida en el encabezado")
    for columna in columnas:
        if clasificar_columna(columna) is Sensibilidad.ABSOLUTA:
            raise PaqueteInvalido(f"«{nombre}»: la columna «{columna}» parece un dato personal")
    filas: list[dict[str, str]] = []
    for fila in lector:
        if None in fila:
            raise PaqueteInvalido(
                f"«{nombre}»: la fila {lector.line_num} trae más columnas que el encabezado"
            )
        filas.append({c: (v or "") for c, v in fila.items()})
    return filas


def leer_paquete_zip(ruta: Path, version_id: int, *, campos_permitidos: Sequence[str]) -> PaqueteLeido:
    if not ruta.exists():
        raise PaqueteInvalido(f"El archivo del paquete no está en bronce ({ruta.name})")
    try:
        archivo = zipfile.ZipFile(ruta)
    except zipfile.BadZipFile as error:
        raise PaqueteInvalido("El paquete no es un ZIP válido") from error

    tablas: dict[str, list[dict[str, str]]] = {}
    textos: dict[str, str] = {}
    huellas: dict[str, str] = {}
    descartadas: dict[str, tuple[str, ...]] = {}
    with archivo:
        miembros = [m for m in archivo.infolist() if not m.is_dir()]
        if len(miembros) > LIMITE_MIEMBROS:
            raise PaqueteInvalido(f"El paquete trae demasiados miembros ({len(miembros)})")
        for info in miembros:
            if not nombre_seguro(info.filename):
                raise PaqueteInvalido(f"Nombre de miembro no permitido: «{info.filename}»")
            if info.file_size > LIMITE_MIEMBRO:
                raise PaqueteInvalido(f"«{info.filename}»: el tamaño declarado pasa del tope")
        if sum(m.file_size for m in miembros) > LIMITE_TOTAL:
            raise PaqueteInvalido("El tamaño total del paquete descomprimido pasa del tope")

        for info in miembros:
            clase = clasificar_miembro(info.filename)
            if clase == "ignorado":
                continue
            contenido = _leer_acotado(archivo, info)
            huellas[info.filename] = hashlib.sha256(contenido).hexdigest()
            texto = _decodificar(info.filename, contenido)
            if clase == "texto":
                textos[info.filename] = texto
            else:
                filas, fuera = proyectar(_filas(info.filename, texto), campos_permitidos)
                tablas[info.filename] = filas
                if fuera:
                    descartadas[info.filename] = fuera
    return PaqueteLeido(version_id, tablas, textos, huellas, descartadas)
