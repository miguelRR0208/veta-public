"""Unidad: claves territoriales del INEGI y nombre normalizado (IC-15, ADR-016)."""

import pytest

from veta.territorial.dominio.claves import ClaveInvalida, nivel_de_clave, normalizar_nombre


@pytest.mark.parametrize(
    ("clave", "nivel"),
    [("32", "entidad"), ("32010", "municipio"), ("320100001", "localidad")],
)
def test_el_nivel_sale_del_largo_de_la_clave(clave: str, nivel: str) -> None:
    assert nivel_de_clave(clave) == nivel


@pytest.mark.parametrize("clave", ["3", "320", "3201", "32010000", "ab", "", "32 01", "00", "33"])
def test_claves_invalidas(clave: str) -> None:
    with pytest.raises(ClaveInvalida):
        nivel_de_clave(clave)


@pytest.mark.parametrize(
    ("nombre", "normalizado"),
    [
        ("Cañitas de Felipe Pescador", "canitas de felipe pescador"),
        ("General Pánfilo Natera", "general panfilo natera"),
        ("  Villa   García ", "villa garcia"),
        ("Nochistlán de Mejía", "nochistlan de mejia"),
    ],
)
def test_nombre_normalizado(nombre: str, normalizado: str) -> None:
    assert normalizar_nombre(nombre) == normalizado
