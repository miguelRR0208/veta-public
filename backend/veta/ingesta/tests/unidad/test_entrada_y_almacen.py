"""Unidad: nombre de un archivo en bronce y reglas de la carpeta de entrada (M-08)."""

import pytest

from veta.ingesta.dominio.almacen import nombre_en_bronce
from veta.ingesta.dominio.entrada import TipoEntrada, clasificar_entrada, esta_estable, nombre_ficha

HUELLA = "e87c83c6613026dceaff44c1ac0e949926f6cf055b4522fa16cfa5bb1a594303"


@pytest.mark.parametrize(
    ("original", "esperado"),
    [
        ("794551163061_s.zip", f"e8/{HUELLA}.zip"),
        ("Datos.CSV", f"e8/{HUELLA}.csv"),
        ("sin_extension", f"e8/{HUELLA}"),
        ("raro.ext$", f"e8/{HUELLA}"),
        ("demasiado.extensionlarguisima", f"e8/{HUELLA}"),
    ],
)
def test_el_nombre_en_bronce_es_la_huella_con_su_extension(original: str, esperado: str) -> None:
    assert nombre_en_bronce(HUELLA, original) == esperado


def test_una_huella_invalida_no_tiene_nombre() -> None:
    with pytest.raises(ValueError, match="huella"):
        nombre_en_bronce("no-es-huella", "x.zip")


@pytest.mark.parametrize(
    ("nombre", "tipo"),
    [
        ("794551163061_s.zip", TipoEntrada.ARCHIVO),
        ("iter_32_cpv2020_csv.zip", TipoEntrada.ARCHIVO),
        ("794551163061_s.zip.ficha.json", TipoEntrada.FICHA),
        ("794551163061_s.zip:Zone.Identifier", TipoEntrada.IGNORAR),
        (".oculto", TipoEntrada.IGNORAR),
        ("descarga.zip.part", TipoEntrada.IGNORAR),
        ("descarga.zip.crdownload", TipoEntrada.IGNORAR),
        ("x.zip.motivo.txt", TipoEntrada.IGNORAR),
    ],
)
def test_clasificar_lo_que_hay_en_la_carpeta(nombre: str, tipo: TipoEntrada) -> None:
    assert clasificar_entrada(nombre) is tipo


def test_la_ficha_de_un_archivo_va_a_su_lado() -> None:
    assert nombre_ficha("x.zip") == "x.zip.ficha.json"


def test_un_archivo_que_se_sigue_copiando_no_esta_estable() -> None:
    assert not esta_estable(modificado=100.0, ahora=130.0, espera=60)
    assert esta_estable(modificado=100.0, ahora=160.0, espera=60)
