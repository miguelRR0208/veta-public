"""Unidad: lectura de un paquete ZIP de bronce con datos sintéticos.

Comprueba que se lee lo permitido, que las columnas no permitidas nunca salen del lector y que un paquete
mal armado o peligroso se rechaza completo. Todo el contenido es inventado (R9).
"""

import hashlib
import zipfile
from pathlib import Path

import pytest

from veta.ingesta.adaptadores.archivos import paquete as modulo
from veta.ingesta.adaptadores.archivos.paquete import leer_paquete_zip
from veta.ingesta.dominio.paquete import PaqueteInvalido

DOCUMENTOS = "doc_id,tipo,titulo\nd-1,prensa,Primer documento\nd-2,video,Segundo documento\n"


def _zip(ruta: Path, miembros: dict[str, bytes | str]) -> Path:
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, contenido in miembros.items():
            z.writestr(nombre, contenido)
    return ruta


def test_lee_tablas_textos_y_huellas(tmp_path: Path) -> None:
    ruta = _zip(
        tmp_path / "p.zip",
        {
            "tablas/documentos.csv": "﻿" + DOCUMENTOS,
            "textos/d-1.txt": "[titular] Primer documento\n[§1] Un párrafo con ñ y acentos.\n",
            "manifiesto.json": '{"contrato": "1.1"}\n',
            "otros/imagen.png": b"\x89PNG",
        },
    )
    p = leer_paquete_zip(ruta, 7, campos_permitidos=("doc_id", "tipo", "titulo"))
    assert p.version_id == 7
    assert p.tablas["tablas/documentos.csv"] == [
        {"doc_id": "d-1", "tipo": "prensa", "titulo": "Primer documento"},
        {"doc_id": "d-2", "tipo": "video", "titulo": "Segundo documento"},
    ]
    assert p.textos["textos/d-1.txt"].endswith("Un párrafo con ñ y acentos.\n")
    assert p.textos["manifiesto.json"] == '{"contrato": "1.1"}\n'
    assert "otros/imagen.png" not in p.textos and "otros/imagen.png" not in p.huellas  # lo ignorado no se lee
    assert p.huellas["textos/d-1.txt"] == hashlib.sha256(p.textos["textos/d-1.txt"].encode()).hexdigest()


def test_las_columnas_no_permitidas_no_salen_del_lector(tmp_path: Path) -> None:
    ruta = _zip(tmp_path / "p.zip", {"tablas/documentos.csv": "doc_id,telefono\nd-1,5512345678\n"})
    p = leer_paquete_zip(ruta, 1, campos_permitidos=("doc_id",))
    assert p.tablas["tablas/documentos.csv"] == [{"doc_id": "d-1"}]
    assert p.columnas_descartadas["tablas/documentos.csv"] == ("telefono",)
    assert "5512345678" not in str(p)


def test_una_columna_de_dato_personal_absoluta_rechaza_el_paquete_aunque_este_en_la_lista(
    tmp_path: Path,
) -> None:
    ruta = _zip(tmp_path / "p.zip", {"tablas/documentos.csv": "doc_id,curp\nd-1,XXXX\n"})
    with pytest.raises(PaqueteInvalido, match="curp"):
        leer_paquete_zip(ruta, 1, campos_permitidos=("doc_id", "curp"))


def test_sin_lista_de_campos_se_lee_todo(tmp_path: Path) -> None:
    ruta = _zip(tmp_path / "p.zip", {"tablas/a.csv": "x,y\n1,2\n"})
    assert leer_paquete_zip(ruta, 1, campos_permitidos=()).tablas["tablas/a.csv"] == [{"x": "1", "y": "2"}]


def test_una_tabla_sin_filas_es_valida(tmp_path: Path) -> None:
    ruta = _zip(tmp_path / "p.zip", {"tablas/a.csv": "x,y\n"})
    assert leer_paquete_zip(ruta, 1, campos_permitidos=()).tablas["tablas/a.csv"] == []


@pytest.mark.parametrize("nombre", ["../fuera.csv", "/abs.csv", "tablas/../../x.csv", "a\\b.csv"])
def test_un_miembro_con_nombre_peligroso_rechaza_todo_el_paquete(tmp_path: Path, nombre: str) -> None:
    ruta = _zip(tmp_path / "p.zip", {"tablas/ok.csv": "x\n1\n", nombre: "x\n1\n"})
    with pytest.raises(PaqueteInvalido, match="Nombre de miembro"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_un_csv_que_no_es_utf8_se_rechaza(tmp_path: Path) -> None:
    ruta = _zip(tmp_path / "p.zip", {"tablas/a.csv": "x\nmaría\n".encode("cp1252")})
    with pytest.raises(PaqueteInvalido, match="UTF-8"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_una_fila_con_mas_columnas_que_el_encabezado_se_rechaza(tmp_path: Path) -> None:
    ruta = _zip(tmp_path / "p.zip", {"tablas/a.csv": "x,y\n1,2,3\n"})
    with pytest.raises(PaqueteInvalido, match="más columnas"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_un_encabezado_repetido_se_rechaza(tmp_path: Path) -> None:
    ruta = _zip(tmp_path / "p.zip", {"tablas/a.csv": "x,x\n1,2\n"})
    with pytest.raises(PaqueteInvalido, match="repetida"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_un_texto_que_no_es_utf8_se_rechaza(tmp_path: Path) -> None:
    ruta = _zip(tmp_path / "p.zip", {"textos/a.txt": "maría".encode("cp1252")})
    with pytest.raises(PaqueteInvalido, match="UTF-8"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_no_es_un_zip(tmp_path: Path) -> None:
    ruta = tmp_path / "p.zip"
    ruta.write_bytes(b"esto no es un zip")
    with pytest.raises(PaqueteInvalido, match="ZIP"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_el_archivo_no_existe(tmp_path: Path) -> None:
    with pytest.raises(PaqueteInvalido, match="no está"):
        leer_paquete_zip(tmp_path / "no_esta.zip", 1, campos_permitidos=())


def test_demasiados_miembros(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modulo, "LIMITE_MIEMBROS", 3)
    ruta = _zip(tmp_path / "p.zip", {f"textos/{i}.txt": "x" for i in range(4)})
    with pytest.raises(PaqueteInvalido, match="miembros"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_un_miembro_demasiado_grande_se_rechaza_sin_descomprimirlo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(modulo, "LIMITE_MIEMBRO", 1000)
    ruta = _zip(tmp_path / "p.zip", {"textos/grande.txt": "a" * 100_000})  # se comprime a casi nada
    with pytest.raises(PaqueteInvalido, match="tamaño"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_el_total_descomprimido_tiene_tope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modulo, "LIMITE_TOTAL", 1500)
    ruta = _zip(tmp_path / "p.zip", {f"textos/{i}.txt": "a" * 1000 for i in range(3)})
    with pytest.raises(PaqueteInvalido, match="total"):
        leer_paquete_zip(ruta, 1, campos_permitidos=())


def test_un_zip_dentro_de_otro_no_se_abre(tmp_path: Path) -> None:
    interno = _zip(tmp_path / "interno.zip", {"tablas/a.csv": "x\n1\n"})
    ruta = _zip(tmp_path / "p.zip", {"adentro.zip": interno.read_bytes(), "tablas/b.csv": "y\n2\n"})
    p = leer_paquete_zip(ruta, 1, campos_permitidos=())
    assert list(p.tablas) == ["tablas/b.csv"]
