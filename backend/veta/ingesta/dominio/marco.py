"""Reglas del Marco Geoestadístico (E7, Sesión 2): el ámbito urbano/rural de la capa `00l`.

La capa `00l` del integrado trae las localidades con su ámbito. El INEGI lo escribe como
«Urbano» o «Rural» (Catálogo Único: dominio «Urbano, Rural»); VETA lo guarda como el dominio
cerrado `dom_ambito_localidad` (`urbana` / `rural`). Cualquier otro valor detiene el registro: el
ámbito de una localidad no se adivina.
"""

# Lo que acepta la capa `00l`, en minúsculas y sin acentos, hacia el dominio cerrado.
AMBITOS_00L = {
    "u": "urbana",
    "urbano": "urbana",
    "r": "rural",
    "rural": "rural",
}


def ambito_00l(valor: object) -> str | None:
    """El ámbito de una localidad de la capa `00l` en el dominio cerrado, o None si no es válido."""
    if not isinstance(valor, str):
        return None
    return AMBITOS_00L.get(valor.strip().lower())
