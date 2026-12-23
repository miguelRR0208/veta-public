"""Unidad: tipo de casilla (D-24) tal como lo escriben los cómputos del IEEZ de 2021 y 2024.

Los casos salen de los valores que aparecen en los archivos reales (4 nov 2026).
"""

import pytest

from veta.territorial.dominio.casillas import CasillaInvalida, TipoCasilla, casilla_2021, casilla_2024


@pytest.mark.parametrize(
    ("tipo", "id_casilla", "ext_contigua", "seccion", "esperado"),
    [
        ("B", 1, 0, 1820, TipoCasilla("basica")),
        (" B", 1, None, "1820", TipoCasilla("basica")),
        ("  C ", 2, 0, 1820, TipoCasilla("contigua", 2)),
        ("C", "3", "", 1820, TipoCasilla("contigua", 3)),
        ("E ", 1, 0, 194, TipoCasilla("extraordinaria", 1)),
        ("E", 2, 4, 194, TipoCasilla("extraordinaria", 2, 4)),
        ("S", 1, 0, 1820, TipoCasilla("especial", 1)),
        # VOTOMEX: «B» con sección 0.
        ("B", 1, 0, 0, TipoCasilla("extranjero")),
    ],
)
def test_casilla_2021(
    tipo: str,
    id_casilla: int | str,
    ext_contigua: int | str | None,
    seccion: int | str,
    esperado: TipoCasilla,
) -> None:
    assert casilla_2021(tipo, id_casilla, ext_contigua, seccion) == esperado


def test_acta_rp_de_especial_2021() -> None:
    assert casilla_2021("S", 1, 0, 1820, principio="rp") == TipoCasilla("especial", 1, principio="rp")


@pytest.mark.parametrize(
    ("tipo", "id_casilla", "principio"),
    [("X", 1, "mr"), ("C", None, "mr"), ("C", "dos", "mr"), ("B", 1, "rp"), ("S", 1, "otro")],
)
def test_casilla_2021_invalida(tipo: str, id_casilla: int | str | None, principio: str) -> None:
    with pytest.raises(CasillaInvalida):
        casilla_2021(tipo, id_casilla, 0, 1820, principio=principio)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Básica", TipoCasilla("basica")),
        (" BASICA ", TipoCasilla("basica")),
        ("Contigua 3", TipoCasilla("contigua", 3)),
        ("Extraordinaria 1", TipoCasilla("extraordinaria", 1)),
        ("Extraordinaria 1 Contigua 2", TipoCasilla("extraordinaria", 1, 2)),
        ("Especial", TipoCasilla("especial")),
        ("Especial RP", TipoCasilla("especial", principio="rp")),
        ("Especial 2 RP", TipoCasilla("especial", 2, principio="rp")),
        ("Voto Anticipado 1", TipoCasilla("voto_anticipado", 1)),
        ("Voto  anticipado\n12", TipoCasilla("voto_anticipado", 12)),
    ],
)
def test_casilla_2024(texto: str, esperado: TipoCasilla) -> None:
    assert casilla_2024(texto) == esperado


@pytest.mark.parametrize("texto", ["Contigua", "Básica 1", "Especial MR", "Casilla", ""])
def test_casilla_2024_invalida(texto: str) -> None:
    with pytest.raises(CasillaInvalida):
        casilla_2024(texto)
