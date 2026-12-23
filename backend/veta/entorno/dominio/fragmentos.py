"""Texto numerado de un documento y comparación de citas (puro, sin Django).

Cada documento llega en el paquete como un texto de una línea por fragmento:
`[titular] …`, `[§3] …` (párrafo de una nota) o `[00:01:44] …` (bloque de un video). Es el mismo texto
que se leyó al extraer las afirmaciones, así que el localizador de cada afirmación apunta a su
fragmento exacto.

La cita directa se compara con el fragmento exacto, no con sus vecinos (más estricto que el prototipo, que
aceptaba también el anterior y el siguiente y por eso no notó textos que cambiaron después de la
extracción).
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

DUDOSO = "⟨?⟩"
_LINEA = re.compile(r"\[(titular|§\d+|\d{2}:\d{2}:\d{2})\] (.*)")


class TextoInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Fragmento:
    localizador: str
    texto: str
    orden: int
    dudoso: bool


def fragmentar(texto: str) -> list[Fragmento]:
    fragmentos: list[Fragmento] = []
    vistos: set[str] = set()
    for numero, linea in enumerate(texto.splitlines(), 1):
        if not linea.strip():
            continue
        m = _LINEA.fullmatch(linea.rstrip())
        if m is None:
            raise TextoInvalido(
                f"línea {numero}: no empieza con un localizador ([titular], [§n] o [hh:mm:ss])"
            )
        localizador, contenido = m.group(1), m.group(2).strip()
        if localizador in vistos:
            raise TextoInvalido(f"línea {numero}: localizador repetido ({localizador})")
        vistos.add(localizador)
        fragmentos.append(Fragmento(localizador, contenido, len(fragmentos) + 1, DUDOSO in contenido))
    if not fragmentos:
        raise TextoInvalido("el texto no trae ningún fragmento")
    return fragmentos


def palabras(fragmentos: Sequence[Fragmento]) -> int:
    return sum(len(f.texto.split()) for f in fragmentos)


def normalizar(texto: str) -> str:
    """Minúsculas, sin acentos ni signos: para comparar, nunca para citar."""
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", t).strip()


def cobertura_de_cita(cita: str, fragmento: str) -> float:
    """Fracción de las palabras de la cita que aparecen en el fragmento (0 a 1). Una cita vacía no se puede
    verificar y cubre 0."""
    palabras_cita = normalizar(cita).split()
    if not palabras_cita:
        return 0.0
    fuente = set(normalizar(fragmento).split())
    return sum(p in fuente for p in palabras_cita) / len(palabras_cita)
