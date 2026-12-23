"""Unidad: texto numerado de un documento (`[titular]`, `[§n]`, `[hh:mm:ss]`) y comparación de una cita.

El texto llega en el paquete como una línea por fragmento; el localizador de cada afirmación apunta a
uno de ellos.
"""

import pytest

from veta.entorno.dominio.fragmentos import (
    Fragmento,
    TextoInvalido,
    cobertura_de_cita,
    fragmentar,
    palabras,
)

TEXTO = "[titular] Un titular\n[§1] Primer párrafo.\n[§2] Segundo párrafo con ⟨?⟩ un tramo dudoso.\n"


def test_fragmentar_conserva_el_orden_y_marca_los_tramos_dudosos() -> None:
    f = fragmentar(TEXTO)
    assert [x.localizador for x in f] == ["titular", "§1", "§2"]
    assert [x.orden for x in f] == [1, 2, 3]
    assert f[1] == Fragmento("§1", "Primer párrafo.", 2, False)
    assert f[2].dudoso is True and f[0].dudoso is False


def test_fragmentar_un_video_con_minutos() -> None:
    f = fragmentar("[titular] Entrevista\n[00:00:00] Hola.\n[00:01:44] Seguimos.\n")
    assert [x.localizador for x in f] == ["titular", "00:00:00", "00:01:44"]


def test_un_texto_sin_lineas_validas_es_invalido() -> None:
    with pytest.raises(TextoInvalido):
        fragmentar("")
    with pytest.raises(TextoInvalido, match="línea 2"):
        fragmentar("[titular] x\nesto no lleva localizador\n")


def test_un_localizador_repetido_es_invalido() -> None:
    with pytest.raises(TextoInvalido, match="repetido"):
        fragmentar("[titular] x\n[§1] a\n[§1] b\n")


def test_las_lineas_en_blanco_se_ignoran() -> None:
    assert len(fragmentar("[titular] x\n\n[§1] a\n\n")) == 2


def test_contar_palabras_de_los_fragmentos() -> None:
    assert palabras(fragmentar(TEXTO)) == 2 + 2 + 7  # «Un titular», «Primer párrafo.» y el tercero (7)


def test_una_cita_textual_cubre_el_100() -> None:
    assert cobertura_de_cita("Primer párrafo", "Primer párrafo.") == 1.0


def test_la_comparacion_ignora_acentos_mayusculas_y_signos() -> None:
    assert cobertura_de_cita("PRIMER parrafo!", "primer párrafo") == 1.0


def test_una_cita_inventada_cubre_poco() -> None:
    assert cobertura_de_cita("algo que nunca se dijo aquí", "Primer párrafo.") < 0.2


def test_una_cita_vacia_no_se_puede_verificar() -> None:
    assert cobertura_de_cita("  ", "Primer párrafo.") == 0.0
