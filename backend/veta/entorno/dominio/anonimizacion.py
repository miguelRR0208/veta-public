"""Anonimización al ingresar (ADR-033, RF-G-09, R5).

Todo texto de discurso (nota recolectada, texto pegado a mano, transcripción o archivo propio) pasa por aquí
antes de guardarse en plata. Las personas del público se reemplazan por «[persona del público]»; los actores
públicos (catálogo de actores y vocabulario público: cargos, instituciones, lugares) conservan su nombre.

Dos piezas, ambas por reglas (no es un modelo de IA, así que no se registra en `operacion.uso_ia`):

1. **Reglas de contexto** (reemplazan solas): un nombre propio justo después de un disparador («quien se
   identificó como», «la vecina», «doña») o justo antes de un descriptor («, vecino de…», «, de 45 años»).
   Los disparadores y descriptores se configuran en la semilla `catalogos/discurso/anonimizacion.csv`.
2. **Detector de nombres** (no reemplaza): secuencias de dos o más palabras con mayúscula que no están en el
   diccionario público. Se devuelven solo sus posiciones, nunca el nombre, para que el operador confirme en
   la captura.

El resultado no guarda nombres: solo el texto ya anonimizado, el número de reemplazos y las posiciones por
revisar.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from veta.entorno.dominio.fragmentos import normalizar

MARCA = "[persona del público]"

_MAY = "A-ZÁÉÍÓÚÜÑ"
_MIN = "a-záéíóúüñ"
_PALABRA = rf"[{_MAY}][{_MIN}]+"
_UNION = r"(?:\s+(?:de\s+(?:la\s+|los\s+|las\s+)?|del\s+)?)"
# Un nombre: de 1 a 4 palabras con mayúscula, con «de», «de la» o «del» entre ellas. Sin «y»: juntaría a
# dos personas (un actor y alguien del público) en un solo nombre.
NOMBRE = rf"{_PALABRA}(?:{_UNION}{_PALABRA}){{0,3}}"
# Candidato del detector: al menos dos palabras con mayúscula.
_NOMBRE_COMPUESTO = re.compile(rf"\b{_PALABRA}(?:{_UNION}{_PALABRA}){{1,3}}\b")


class ReglasInvalidas(ValueError):
    pass


@dataclass(frozen=True)
class ReglasAnonimizacion:
    disparadores: tuple[str, ...]  # expresiones que van antes del nombre
    descriptores: tuple[str, ...]  # expresiones que van después del nombre (tras una coma)
    no_nombres: frozenset[str]  # palabras con mayúscula que no son nombres (artículos, cargos), normalizadas

    def __post_init__(self) -> None:
        for expresion in (*self.disparadores, *self.descriptores):
            try:
                re.compile(expresion)
            except re.error as error:
                raise ReglasInvalidas(f"Expresión no válida {expresion!r}: {error}") from error


def leer_reglas(filas: Iterable[dict[str, str]]) -> ReglasAnonimizacion:
    """Filas (`tipo`, `expresion`) con tipo `disparador`, `descriptor` o `no_nombre`."""
    disparadores, descriptores, no_nombres = [], [], []
    for f in filas:
        tipo, expresion = (f.get("tipo") or "").strip(), (f.get("expresion") or "").strip()
        if not tipo or not expresion:
            continue
        if tipo == "disparador":
            disparadores.append(expresion)
        elif tipo == "descriptor":
            descriptores.append(expresion)
        elif tipo == "no_nombre":
            no_nombres.append(normalizar(expresion))
        else:
            raise ReglasInvalidas(f"Tipo de regla desconocido: {tipo!r}")
    return ReglasAnonimizacion(tuple(disparadores), tuple(descriptores), frozenset(no_nombres))


@dataclass(frozen=True)
class DiccionarioPublico:
    """Nombres que se conservan: patrones de los actores (sobre texto normalizado) y términos públicos."""

    patrones_actores: tuple[re.Pattern[str], ...]
    terminos: frozenset[str]  # normalizados

    @classmethod
    def crear(
        cls, patrones: Iterable[re.Pattern[str] | None], terminos: Iterable[str]
    ) -> "DiccionarioPublico":
        return cls(
            tuple(p for p in patrones if p is not None),
            frozenset(t for t in (normalizar(x) for x in terminos) if t),
        )

    def es_publico(self, nombre: str) -> bool:
        n = normalizar(nombre)
        if not n:
            return True
        if n in self.terminos or any(p.search(n) for p in self.patrones_actores):
            return True
        # Un nombre que contiene un término público de dos o más palabras («Guardia Nacional de Fresnillo»).
        return any(" " in t and t in n for t in self.terminos)


@dataclass(frozen=True)
class ResultadoAnonimizacion:
    texto: str
    reemplazos: int
    por_revisar: tuple[tuple[int, int], ...]  # (inicio, fin) en `texto`; sin el nombre


def _partir(nombre: str, no_nombres: frozenset[str]) -> tuple[str, str]:
    """(prefijo, nombre): separa del inicio las palabras que no son nombres («Según», «Doña»)."""
    i = 0
    for m in re.finditer(r"\S+\s*", nombre):
        if normalizar(m.group(0)) not in no_nombres:
            break
        i = m.end()
    return nombre[:i], nombre[i:]


def anonimizar(
    texto: str, diccionario: DiccionarioPublico, reglas: ReglasAnonimizacion
) -> ResultadoAnonimizacion:
    reemplazos = 0

    def sustituir(m: re.Match[str]) -> str:
        nonlocal reemplazos
        prefijo, nombre = _partir(m.group("nombre"), reglas.no_nombres)
        if not nombre or diccionario.es_publico(nombre):
            return m.group(0)
        reemplazos += 1
        completo, base = m.group(0), m.start()
        inicio, fin = m.span("nombre")
        return completo[: inicio - base] + prefijo + MARCA + completo[fin - base :]

    resultado = texto
    for d in reglas.disparadores:
        resultado = re.sub(rf"(?i:{d})\s+(?P<nombre>{NOMBRE})", sustituir, resultado)
    for d in reglas.descriptores:
        resultado = re.sub(rf"(?P<nombre>{NOMBRE})\s*,\s*(?i:{d})", sustituir, resultado)

    por_revisar = []
    for m in _NOMBRE_COMPUESTO.finditer(resultado):
        prefijo, nombre = _partir(m.group(0), reglas.no_nombres)
        palabras = nombre.split()
        if len(palabras) < 2 or diccionario.es_publico(nombre):
            continue
        if any(normalizar(x) in reglas.no_nombres for x in palabras):
            continue
        por_revisar.append((m.start() + len(prefijo), m.end()))
    return ResultadoAnonimizacion(resultado, reemplazos, tuple(por_revisar))


def anonimizar_fragmentos(
    textos: Sequence[str], diccionario: DiccionarioPublico, reglas: ReglasAnonimizacion
) -> list[ResultadoAnonimizacion]:
    return [anonimizar(t, diccionario, reglas) for t in textos]
