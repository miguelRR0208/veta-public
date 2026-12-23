"""Tema de un registro de trayectoria (E8, sesión 7; contrato 1.4, 9 dic 2026; UI-08).

Desde el contrato 1.4 manda la clasificación de la fuente oficial (`tema_fuente`, p. ej. los temas del
SIL): la pantalla agrupa por esa etiqueta y una semilla editable (`catalogos/discurso/temas_fuente.csv`) la
traduce al catálogo del discurso para cruzarla con lo que dice el actor. Si el registro no trae tema de la
fuente, se usa la regla de palabras de abajo como respaldo.

`oro.trayectoria` no trae tema propio: para agrupar las votaciones «por tema» se aplican reglas de palabras de
una semilla editable (`catalogos/discurso/temas_trayectoria.csv`) sobre la descripción del registro. Gana la
primera regla que coincide (por `orden`); lo que no coincide queda sin tema. Es una asignación mecánica, no un
juicio: la pantalla la marca «tema asignado por palabras» (R11). Código puro.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

SIN_TEMA = "sin_tema"


def plano(texto: str) -> str:
    """Minúsculas sin acentos y con espacios simples."""
    sin = unicodedata.normalize("NFKD", texto)
    sin = "".join(c for c in sin if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin.lower()).strip()


@dataclass(frozen=True)
class ReglaTema:
    orden: int
    tema: str
    patron: str  # tal como está en la semilla («miner*» = cualquier palabra que empiece así)
    expresion: re.Pattern[str]


class SemillaTemasInvalida(ValueError):
    pass


def leer_reglas(filas: Iterable[Mapping[str, str]]) -> list[ReglaTema]:
    reglas: list[ReglaTema] = []
    errores: list[str] = []
    for n, fila in enumerate(filas, start=2):
        tema = (fila.get("tema") or "").strip()
        crudo = (fila.get("patron") or "").strip()
        orden = (fila.get("orden") or "").strip()
        prefijo = crudo.endswith("*")
        base = plano(crudo.rstrip("*"))
        if not tema or not base or not orden.isdigit():
            errores.append(f"renglón {n}: hacen falta orden (número), tema y patrón")
            continue
        fin = "" if prefijo else r"(?![a-z0-9])"
        reglas.append(ReglaTema(int(orden), tema, crudo, re.compile(rf"(?<![a-z0-9]){re.escape(base)}{fin}")))
    if errores:
        raise SemillaTemasInvalida("; ".join(errores))
    return sorted(reglas, key=lambda r: r.orden)


def tema_de(texto: str, reglas: Sequence[ReglaTema]) -> str | None:
    """El tema de la primera regla que coincide con el texto, o None."""
    llano = plano(texto)
    for regla in reglas:
        if regla.expresion.search(llano):
            return regla.tema
    return None


# --- tema de la fuente (contrato 1.4)

ORIGEN_FUENTE = "fuente"
ORIGEN_PALABRAS = "palabras"


def leer_equivalencias(filas: Iterable[Mapping[str, str]]) -> dict[str, str]:
    """Etiqueta de la fuente (sin acentos ni mayúsculas) → clave del catálogo del discurso; "" si no tiene
    equivalente. La columna `fuente` es informativa: una etiqueta igual en dos fuentes significa lo mismo."""
    equivalencias: dict[str, str] = {}
    errores: list[str] = []
    for n, fila in enumerate(filas, start=2):
        etiqueta = plano(fila.get("etiqueta") or "")
        if not etiqueta:
            errores.append(f"renglón {n}: hace falta la etiqueta")
            continue
        equivalencias[etiqueta] = (fila.get("tema") or "").strip()
    if errores:
        raise SemillaTemasInvalida("; ".join(errores))
    return equivalencias


@dataclass(frozen=True)
class TemaAsignado:
    nombre: str  # lo que se muestra y por lo que se agrupa: la etiqueta de la fuente o el tema del catálogo
    origen: str  # fuente, palabras o sin_tema
    catalogo: tuple[str, ...]  # claves del catálogo del discurso, para cruzar con lo que dice el actor


def asignar(
    etiquetas: Sequence[str],
    descripcion: str,
    reglas: Sequence[ReglaTema],
    equivalencias: Mapping[str, str],
    nombres: Mapping[str, str],
) -> TemaAsignado:
    """El tema de la fuente si lo hay (el primero que da); si no, el de las palabras; si no, sin tema."""
    if etiquetas:
        # Solo las claves del catálogo vigente (`nombres`): una equivalencia vieja no inventa temas.
        claves = tuple(
            dict.fromkeys(
                e for e in (equivalencias.get(plano(x), "") for x in etiquetas) if e and e in nombres
            )
        )
        return TemaAsignado(etiquetas[0], ORIGEN_FUENTE, claves)
    por_palabras = tema_de(descripcion, reglas)
    if por_palabras:
        return TemaAsignado(nombres.get(por_palabras, por_palabras), ORIGEN_PALABRAS, (por_palabras,))
    return TemaAsignado("Sin tema", SIN_TEMA, ())
