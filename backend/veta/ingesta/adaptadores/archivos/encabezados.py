"""Lectura de encabezados para el filtro RT-13: solo nombres de columna, nunca filas.

- CSV: la primera línea, en UTF-8 (con o sin BOM) o cp1252 (lo que usa el INEGI en la Intercensal).
- DBF (la tabla de atributos de un shapefile): los nombres de campo del encabezado.
- ZIP: cada CSV, DBF y XLSX (hoja por hoja) de adentro, y los ZIP anidados hasta dos niveles (el Marco
  Geoestadístico trae
  un ZIP por estado y uno integrado dentro del paquete nacional).
- XLSX (E3): cada hoja es un miembro; su encabezado es la primera fila con al menos tres celdas de texto
  (el IEEZ pone el título arriba). Ver `xlsx.py`.
- JSON (E6): solo el sobre `veta-api-1` que arma M-02; cada ruta de registros es un miembro y sus columnas
  son los nombres de campo de esos registros. Un JSON cualquiera no entra: no se sabe dónde están los datos.

E13: un conjunto puede declarar las tablas que su procesador lee (`configuracion.tablas`: miembros de un
ZIP por su nombre, hojas de un XLSX por su título). Entonces solo se revisan esas: las demás no se leen
nunca, y sus títulos no pueden detener el archivo (la ENVE trae una tabla cuyo título dice «correo
electrónico»; los tabulados de pobreza y la Memoria del IMSS traen hojas sin encabezado). Si falta una
tabla declarada, el archivo no entra.

Un formato sin lector, o un ZIP sin tablas, se declara con FormatoNoAdmitido: sin ver las columnas no se
puede saber si hay datos personales, así que no entra.
"""

import csv
import json
import tempfile
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import IO

from veta.ingesta.dominio.respuestas import columnas_de_sobre
from veta.ingesta.puertos.bronce import FormatoNoAdmitido

from .xlsx import encabezados_xlsx

_PROFUNDIDAD_MAXIMA = 2
_LIMITE_LINEA = 1024 * 1024


def _decodificar(crudo: bytes) -> str:
    for codificacion in ("utf-8-sig", "cp1252"):
        try:
            return crudo.decode(codificacion)
        except UnicodeDecodeError:
            continue
    raise FormatoNoAdmitido("El encabezado del CSV no está en UTF-8 ni en cp1252")


def _columnas_csv(flujo: IO[bytes]) -> list[str]:
    primera = flujo.readline(_LIMITE_LINEA)
    texto = _decodificar(primera).rstrip("\r\n")
    return [c.strip() for c in next(csv.reader([texto]), [])]


def _columnas_dbf(flujo: IO[bytes]) -> list[str]:
    flujo.read(32)
    columnas: list[str] = []
    while True:
        descriptor = flujo.read(32)
        if not descriptor or descriptor[0] == 0x0D:
            return columnas
        columnas.append(descriptor[:11].split(b"\0")[0].decode("latin-1").strip())


def _del_zip(
    archivo: zipfile.ZipFile, prefijo: str, nivel: int, solo: Sequence[str] = ()
) -> dict[str, list[str]]:
    tablas: dict[str, list[str]] = {}
    for miembro in archivo.infolist():
        if miembro.is_dir():
            continue
        nombre = miembro.filename.lower()
        llave = f"{prefijo}{miembro.filename}"
        if nombre.endswith(".csv"):
            with archivo.open(miembro) as flujo:
                tablas[llave] = _columnas_csv(flujo)
        elif nombre.endswith(".dbf"):
            with archivo.open(miembro) as flujo:
                tablas[llave] = _columnas_dbf(flujo)
        elif nombre.endswith(".xlsx"):
            # E13, sesión 5: libros en un ZIP (ENCIG, sección IV); `solo` son sus hojas declaradas.
            with archivo.open(miembro) as flujo, tempfile.TemporaryDirectory() as carpeta:
                copia = Path(carpeta) / Path(miembro.filename).name
                copia.write_bytes(flujo.read())
                for hoja, columnas in encabezados_xlsx(copia, solo).items():
                    tablas[f"{llave}/{hoja}"] = columnas
        elif nombre.endswith(".zip") and nivel < _PROFUNDIDAD_MAXIMA:
            with archivo.open(miembro) as flujo, zipfile.ZipFile(flujo) as anidado:
                tablas.update(_del_zip(anidado, f"{llave}/", nivel + 1, solo))
    return tablas


def _solo_declaradas(tablas: dict[str, list[str]], solo: Sequence[str], archivo: str) -> dict[str, list[str]]:
    """Las tablas del ZIP cuyo nombre (con o sin carpeta) es uno de los declarados."""
    elegidas = {
        llave: columnas
        for llave, columnas in tablas.items()
        if any(llave == nombre or llave.endswith(f"/{nombre}") for nombre in solo)
    }
    faltan = [n for n in solo if not any(k == n or k.endswith(f"/{n}") for k in elegidas)]
    if faltan:
        raise FormatoNoAdmitido(f"«{archivo}» no trae las tablas declaradas: {', '.join(faltan)}")
    return elegidas


class LectorEncabezadosArchivo:
    def encabezados(self, ruta: Path, solo: Sequence[str] = ()) -> dict[str, list[str]]:
        extension = ruta.suffix.lower()
        if extension == ".csv":
            with ruta.open("rb") as flujo:
                return {ruta.name: _columnas_csv(flujo)}
        if extension == ".dbf":
            with ruta.open("rb") as flujo:
                return {ruta.name: _columnas_dbf(flujo)}
        if extension == ".zip":
            try:
                with zipfile.ZipFile(ruta) as archivo:
                    tablas = _del_zip(archivo, "", 1, solo)
            except zipfile.BadZipFile as error:
                raise FormatoNoAdmitido(f"«{ruta.name}» no es un ZIP válido") from error
            if not tablas:
                raise FormatoNoAdmitido(f"«{ruta.name}» no trae ninguna tabla (CSV o DBF)")
            return _solo_declaradas(tablas, solo, ruta.name) if solo else tablas
        if extension == ".xlsx":
            return encabezados_xlsx(ruta, solo)
        if extension == ".json":
            try:
                with ruta.open(encoding="utf-8") as flujo:
                    return columnas_de_sobre(json.load(flujo))
            except (UnicodeDecodeError, ValueError) as error:
                raise FormatoNoAdmitido(f"«{ruta.name}»: {error}") from error
        if extension == ".pdf":
            # M-05: un PDF no tiene columnas hasta extraer sus tablas. El filtro RT-13 se aplica después, al
            # encabezado de cada tabla (una columna personal la descarta). Sin revisión no pasa a plata (R7).
            with ruta.open("rb") as flujo:
                if flujo.read(5) != b"%PDF-":
                    raise FormatoNoAdmitido(f"«{ruta.name}» no es un PDF")
            return {}
        raise FormatoNoAdmitido(f"Formato «{extension or 'sin extensión'}» sin lector de encabezados")
