"""Unidad (disco temporal): almacén de bronce por huella y lector de encabezados.

Los archivos de prueba son sintéticos: nombres de columna y números inventados, sin datos de personas.
"""

import hashlib
import io
import struct
import zipfile
from pathlib import Path

import pytest

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.puertos.bronce import FormatoNoAdmitido


def _dbf(campos: list[str]) -> bytes:
    """Encabezado mínimo de un .dbf (dBase III) con campos de texto y sin registros."""
    cabecera = struct.pack("<BBBBIHH20x", 3, 126, 1, 1, 0, 32 + 32 * len(campos) + 1, 11)
    descriptores = b"".join(
        c.encode("ascii").ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([10]) + b"\0" * 15 for c in campos
    )
    return cabecera + descriptores + b"\r"


def _zip(miembros: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, contenido in miembros.items():
            z.writestr(nombre, contenido)
    return buffer.getvalue()


# --- Almacén


def test_guardar_copia_por_huella_y_conserva_el_original(tmp_path: Path) -> None:
    origen = tmp_path / "entrada" / "datos.zip"
    origen.parent.mkdir()
    origen.write_bytes(b"contenido de prueba")
    almacen = AlmacenEnDisco(tmp_path / "bronce")

    guardado = almacen.guardar(origen)

    huella = hashlib.sha256(b"contenido de prueba").hexdigest()
    assert (guardado.sha256, guardado.bytes) == (huella, len(b"contenido de prueba"))
    assert guardado.ruta == f"{huella[:2]}/{huella}.zip"
    assert (tmp_path / "bronce" / guardado.ruta).read_bytes() == b"contenido de prueba"
    assert origen.exists()


def test_guardar_dos_veces_no_duplica_ni_deja_temporales(tmp_path: Path) -> None:
    origen = tmp_path / "a.csv"
    origen.write_bytes(b"x,y\n1,2\n")
    almacen = AlmacenEnDisco(tmp_path / "bronce")

    primero, segundo = almacen.guardar(origen), almacen.guardar(origen)

    assert primero == segundo
    archivos = [p for p in (tmp_path / "bronce").rglob("*") if p.is_file()]
    assert archivos == [tmp_path / "bronce" / primero.ruta]


def test_el_archivo_en_bronce_queda_de_solo_lectura(tmp_path: Path) -> None:
    origen = tmp_path / "a.csv"
    origen.write_bytes(b"x\n")
    guardado = AlmacenEnDisco(tmp_path / "bronce").guardar(origen)
    modo = (tmp_path / "bronce" / guardado.ruta).stat().st_mode & 0o777
    assert modo & 0o222 == 0


# --- Encabezados


def test_csv_en_utf8_con_bom(tmp_path: Path) -> None:
    ruta = tmp_path / "a.csv"
    ruta.write_bytes("﻿CVEGEO,NOM_MUN,POBTOT\n32001,Prueba,10\n".encode())
    assert LectorEncabezadosArchivo().encabezados(ruta) == {"a.csv": ["CVEGEO", "NOM_MUN", "POBTOT"]}


def test_csv_en_cp1252(tmp_path: Path) -> None:
    ruta = tmp_path / "a.csv"
    ruta.write_bytes("CVEGEO,ESTIMADOR,Descripción\n32001,Error estándar,x\n".encode("cp1252"))
    assert LectorEncabezadosArchivo().encabezados(ruta) == {"a.csv": ["CVEGEO", "ESTIMADOR", "Descripción"]}


def test_zip_con_csv_dbf_y_un_zip_anidado(tmp_path: Path) -> None:
    interno = _zip({"capas/00mun.dbf": _dbf(["CVEGEO", "NOMGEO"]), "capas/00mun.shp": b"\0" * 10})
    ruta = tmp_path / "paquete.zip"
    ruta.write_bytes(
        _zip(
            {
                "datos/conjunto.csv": b"CVEGEO,POBTOT\n32001,10\n",
                "metadatos/leeme.txt": b"texto",
                "integrado.zip": interno,
            }
        )
    )

    assert LectorEncabezadosArchivo().encabezados(ruta) == {
        "datos/conjunto.csv": ["CVEGEO", "POBTOT"],
        "integrado.zip/capas/00mun.dbf": ["CVEGEO", "NOMGEO"],
    }


def test_un_formato_sin_lector_se_declara(tmp_path: Path) -> None:
    ruta = tmp_path / "a.xyz"
    ruta.write_bytes(b"x")
    with pytest.raises(FormatoNoAdmitido, match="xyz"):
        LectorEncabezadosArchivo().encabezados(ruta)


def test_un_zip_sin_tablas_se_declara(tmp_path: Path) -> None:
    ruta = tmp_path / "a.zip"
    ruta.write_bytes(_zip({"leeme.txt": b"x"}))
    with pytest.raises(FormatoNoAdmitido, match="tabla"):
        LectorEncabezadosArchivo().encabezados(ruta)
