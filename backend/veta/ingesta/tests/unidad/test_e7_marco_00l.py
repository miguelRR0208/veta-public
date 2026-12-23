"""Unidad: el ámbito urbano/rural de la capa `00l` del Marco (E7, Sesión 2).

La capa escribe «Urbano» o «Rural» (Catálogo Único del INEGI); VETA lo guarda como el dominio
cerrado `urbana`/`rural`. Cualquier otro valor es None: el ámbito de una localidad no se adivina.
"""

from veta.ingesta.dominio.marco import ambito_00l


def test_urbano_y_rural_en_sus_dos_formas() -> None:
    assert ambito_00l("Urbano") == "urbana"
    assert ambito_00l("Rural") == "rural"
    assert ambito_00l("U") == "urbana"
    assert ambito_00l("R") == "rural"
    assert ambito_00l("urbano") == "urbana"  # sin distinción de mayúsculas
    assert ambito_00l("  Rural ") == "rural"  # con espacios


def test_otros_valores_no_son_ambito() -> None:
    assert ambito_00l("Urbana") is None
    assert ambito_00l("Mixto") is None
    assert ambito_00l("") is None
    assert ambito_00l(None) is None
    assert ambito_00l(1) is None
