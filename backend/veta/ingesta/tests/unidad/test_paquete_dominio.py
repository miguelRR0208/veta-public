"""Unidad: reglas puras para leer un paquete ZIP aportado (M-08) sin fiarse de su contenido.

El paquete llega de fuera de VETA: sus nombres de miembro, sus tamaños y sus columnas se revisan antes
de leerlo (RT-13, R9). Nada aquí toca archivos.
"""

import pytest

from veta.ingesta.dominio.paquete import (
    PaqueteInvalido,
    clasificar_miembro,
    nombre_seguro,
    proyectar,
)


@pytest.mark.parametrize(
    "nombre", ["tablas/documentos.csv", "textos/p-0a1b2c.txt", "manifiesto.json", "catalogos/actores.csv"]
)
def test_nombres_normales_de_miembro_valen(nombre: str) -> None:
    assert nombre_seguro(nombre)


@pytest.mark.parametrize(
    "nombre",
    [
        "",
        "/etc/passwd",
        "../fuera.csv",
        "tablas/../../fuera.csv",
        "a\\b.csv",
        "tablas/\x00.csv",
        "C:/x.csv",
        "./a.csv",
    ],
)
def test_nombres_peligrosos_de_miembro_no_valen(nombre: str) -> None:
    assert not nombre_seguro(nombre)


@pytest.mark.parametrize(
    ("nombre", "clase"),
    [
        ("tablas/documentos.csv", "tabla"),
        ("TABLAS/DOCUMENTOS.CSV", "tabla"),
        ("textos/p-1.txt", "texto"),
        ("manifiesto.json", "texto"),
        ("LEEME.md", "texto"),
        ("catalogos/otro.xlsx", "ignorado"),
        ("textos/imagen.png", "ignorado"),
        ("sin_extension", "ignorado"),
    ],
)
def test_clasificar_miembro_por_extension(nombre: str, clase: str) -> None:
    assert clasificar_miembro(nombre) == clase


def test_proyectar_deja_solo_las_columnas_permitidas_y_dice_cuales_descarto() -> None:
    filas = [{"a": "1", "b": "2", "c": "3"}, {"a": "4", "b": "5", "c": "6"}]
    salida, descartadas = proyectar(filas, ["a", "c"])
    assert salida == [{"a": "1", "c": "3"}, {"a": "4", "c": "6"}]
    assert descartadas == ("b",)


def test_sin_lista_de_campos_se_deja_todo() -> None:
    filas = [{"a": "1", "b": "2"}]
    assert proyectar(filas, ()) == (filas, ())


def test_proyectar_una_tabla_vacia() -> None:
    assert proyectar([], ["a"]) == ([], ())


def test_el_valor_de_una_columna_descartada_no_queda_en_ninguna_fila() -> None:
    salida, _ = proyectar([{"permitida": "x", "secreta": "dato"}], ["permitida"])
    assert "dato" not in str(salida)


def test_el_error_de_paquete_es_un_valueerror() -> None:
    assert issubclass(PaqueteInvalido, ValueError)
