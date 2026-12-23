"""Claves territoriales del INEGI (ADR-016): siempre texto, con la entidad al inicio.

- Entidad: 2 dígitos, de 01 a 32.
- Municipio: 5 dígitos (entidad + 3 del municipio).
- Localidad: 9 dígitos (municipio + 4 de la localidad).
"""

import re
import unicodedata

NIVEL_POR_LARGO = {2: "entidad", 5: "municipio", 9: "localidad"}


class ClaveInvalida(ValueError):
    pass


def nivel_de_clave(cvegeo: str) -> str:
    if not re.fullmatch(r"\d+", cvegeo) or len(cvegeo) not in NIVEL_POR_LARGO:
        raise ClaveInvalida(f"«{cvegeo}» no es una clave de entidad, municipio o localidad")
    if not 1 <= int(cvegeo[:2]) <= 32:
        raise ClaveInvalida(f"«{cvegeo}» no empieza con una entidad entre 01 y 32")
    return NIVEL_POR_LARGO[len(cvegeo)]


def normalizar_nombre(nombre: str) -> str:
    """Minúsculas, sin acentos y con un solo espacio: para ligar fuentes que traen nombres."""
    sin_acentos = "".join(c for c in unicodedata.normalize("NFKD", nombre) if not unicodedata.combining(c))
    return " ".join(sin_acentos.lower().split())
