"""Utilidades de texto de la recolección, portadas del prototipo (`recoleccion/comun/util.py` y `p2_textos`).

Se conservan sus reglas para que VETA y el prototipo den los mismos ids y el mismo texto limpio con las
mismas entradas (criterio de E10). Lo que el prototipo tenía fijo (la marca de medio propio por nombre,
«b15» o «canal 15») no se porta: decide solo el catálogo de medios (R8).
"""

import hashlib
import re
import urllib.parse
from collections.abc import Mapping, Sequence

from veta.entorno.dominio.fragmentos import normalizar

PREFIJO_PRENSA = "p-"


def huella(*partes: str) -> str:
    """12 caracteres de SHA-1 sobre las partes normalizadas (id estable del prototipo, no es seguridad)."""
    texto = "|".join(normalizar(p) for p in partes)
    return hashlib.sha1(texto.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]


def doc_id_prensa(titulo: str, medio: str) -> str:
    """Mismo id que el prototipo (`p-` + huella del título y el medio): una nota que encuentran los dos es
    un solo documento."""
    return PREFIJO_PRENSA + huella(titulo, medio)


def url_canonica(url: str) -> str:
    p = urllib.parse.urlparse(url or "")
    host = p.netloc.lower().removeprefix("www.")
    return f"{host}{p.path.rstrip('/')}"


def dominio_de(url: str) -> str:
    return urllib.parse.urlparse(url or "").netloc.lower().removeprefix("www.")


def medio_de[T](url: str, por_dominio: Mapping[str, T]) -> T | None:
    """El medio del catálogo para una URL: primero `dominio/carpeta` (oem.com.mx/elsoldezacatecas), luego el
    dominio."""
    p = urllib.parse.urlparse(url or "")
    ruta = p.path.strip("/")
    carpeta = ruta.split("/")[0] if ruta else ""
    dominio = dominio_de(url)
    return por_dominio.get(f"{dominio}/{carpeta}") or por_dominio.get(dominio)


def contar_palabras(texto: str | None) -> int:
    return len((texto or "").split())


def reglas_de_limpieza(texto: str) -> list[re.Pattern[str]]:
    """Una expresión por línea; las vacías y las que empiezan con `#` se ignoran."""
    return [
        re.compile(linea.strip(), re.IGNORECASE)
        for linea in texto.splitlines()
        if linea.strip() and not linea.startswith("#")
    ]


def limpiar(texto: str | None, reglas: Sequence[re.Pattern[str]]) -> str:
    """Quita las líneas vacías y las que coinciden completas con una regla (publicidad, navegación)."""
    salida = []
    for linea in (texto or "").splitlines():
        limpia = linea.strip()
        if not limpia or any(r.fullmatch(limpia) for r in reglas):
            continue
        salida.append(limpia)
    return "\n".join(salida)


def patron_de_actor(patrones: Sequence[str]) -> re.Pattern[str] | None:
    """Une los patrones de búsqueda de un actor (`oro.actor.patrones_busqueda`) en una sola expresión.

    Se aplican sobre texto normalizado (minúsculas, sin acentos ni signos), como en el prototipo. Sin
    patrones no hay forma de reconocer al actor: devuelve None.
    """
    limpios = [p for p in (x.strip() for x in patrones) if p]
    if not limpios:
        return None
    return re.compile("|".join(f"(?:{p})" for p in limpios))
