"""Unidad: lectura de las celdas propias del cómputo por casilla 2024 del IEEZ (distrito con número romano,
sección con la marca de anulada, tipo de casilla y notas al pie). Los valores copian la forma del original,
revisado el 4 nov 2026 (sesión 3)."""

import pytest

from veta.ingesta.adaptadores.conjuntos.ieez import (
    casilla_2024_valida,
    distrito_2024,
    es_nota_al_pie,
    numero_romano,
    seccion_2024,
)


@pytest.mark.parametrize(
    ("texto", "numero"),
    [("I", 1), ("IV", 4), ("IX", 9), ("XIV", 14), ("XVIII", 18), ("XIX", 19), ("xvi", 16)],
)
def test_numero_romano(texto: str, numero: int) -> None:
    assert numero_romano(texto) == numero


@pytest.mark.parametrize("texto", ["", "IIII", "VX", "IC", "ABC", "1", "X1"])
def test_numero_romano_mal_escrito(texto: str) -> None:
    assert numero_romano(texto) is None


@pytest.mark.parametrize(
    ("celda", "distrito"),
    [
        ("ZACATECAS I", 1),
        ("GUADALUPE III", 3),
        ("TLALTENANGO DE SÁNCHEZ ROMÁN XVI", 16),
        ("  SOMBRERETE   XVIII ", 18),
    ],
)
def test_distrito_toma_el_romano_del_final(celda: str, distrito: int) -> None:
    assert distrito_2024(celda) == distrito


@pytest.mark.parametrize("celda", [None, "", "ZACATECAS", "Sin Dato", "*", 3, "XVI ZACATECAS"])
def test_distrito_sin_romano_al_final(celda: object) -> None:
    assert distrito_2024(celda) is None


@pytest.mark.parametrize(
    ("celda", "esperado"),
    [
        (1036, (1036, False)),
        ("* 1036", (1036, True)),
        ("*1811", (1811, True)),
        (" *  1819 ", (1819, True)),
        (None, (None, False)),
        ("1036", ("1036", False)),  # sin marca: el número lo lee `entero`
        ("* abc", ("* abc", False)),  # marca sin número: lo detiene `entero`
    ],
)
def test_seccion_con_marca_de_anulada(celda: object, esperado: tuple[object, bool]) -> None:
    assert seccion_2024(celda) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "Básica",
        "Contigua 1",
        "Contigua 12",
        "Extraordinaria 1",
        "Extraordinaria 2 Contigua 1",
        "Especial",
        "Especial RP",
        "Voto Anticipado 1",
        "BASICA",
        "  Contigua   3 ",
    ],
)
def test_casilla_conocida(texto: str) -> None:
    assert casilla_2024_valida(texto)


@pytest.mark.parametrize("texto", ["", "B", "Contigua", "Especial 1 RP", "Anticipado 1", "Básica 2"])
def test_casilla_desconocida(texto: str) -> None:
    assert not casilla_2024_valida(texto)


@pytest.mark.parametrize(
    "primera",
    ["*", "Sin Dato", " sin dato "],
)
def test_nota_al_pie(primera: str) -> None:
    assert es_nota_al_pie(primera, None)


@pytest.mark.parametrize(
    ("primera", "casilla"),
    [("*", "Básica"), ("APOZOL", None), (None, None), ("ZACATECAS I", None)],
)
def test_no_es_nota_al_pie(primera: object, casilla: object) -> None:
    assert not es_nota_al_pie(primera, casilla)
