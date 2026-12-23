"""Nombre de un archivo en bronce: su huella SHA-256, en una subcarpeta con los dos primeros caracteres.

Así dos copias del mismo archivo ocupan un solo lugar y el nombre prueba el contenido (RT-02).
"""

import re

from .ficha import es_huella_valida

_EXTENSION = re.compile(r"\.[0-9a-z]{1,8}")


def nombre_en_bronce(sha256: str, nombre_original: str) -> str:
    if not es_huella_valida(sha256):
        raise ValueError(f"«{sha256}» no es una huella SHA-256")
    punto = nombre_original.rfind(".")
    extension = nombre_original[punto:].lower() if punto > 0 else ""
    sufijo = extension if _EXTENSION.fullmatch(extension) else ""
    return f"{sha256[:2]}/{sha256}{sufijo}"
