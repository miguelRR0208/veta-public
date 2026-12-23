"""Consolidar propuestas nacidas en VETA (E9, sesión 2; RF-M3-12). Código puro.

Una o más afirmaciones de tipo propuesta o compromiso del mismo actor, aún sin propuesta, se juntan en una
propuesta de gobierno con descripción corta, tema y concreción. El operador decide si es propuesta de gobierno
(la estrategia electoral se queda en afirmaciones, como en el contrato); si el tema es electoral o no tiene
ámbito, se le avisa antes. Los municipios de la propuesta son los de sus afirmaciones.
"""

import re
import unicodedata
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from veta.entorno.dominio.conversacion import TIPOS_PROPUESTA

DESCRIPCION_MINIMA, DESCRIPCION_MAXIMA = 5, 200
_ID = re.compile(r"prop-(?P<anio>\d{4})-(?P<n>\d{4})")


class ConsolidacionInvalida(ValueError):
    def __init__(self, errores: Sequence[str]) -> None:
        super().__init__("; ".join(errores))
        self.errores = tuple(errores)


@dataclass(frozen=True)
class AfirmacionPorConsolidar:
    clave: str
    actor: str
    tipo: str
    tema: str
    concrecion: str
    municipios: tuple[str, ...]
    ligada: bool  # ya sostiene una propuesta


@dataclass(frozen=True)
class EntradaPropuesta:
    afirmaciones: tuple[str, ...]
    descripcion: str
    tema: str
    concrecion: str
    es_de_gobierno: bool  # lo decide el operador
    notas: str = ""


@dataclass(frozen=True)
class PropuestaNueva:
    actor: str
    afirmaciones: tuple[str, ...]
    descripcion: str
    tema: str
    concrecion: str
    municipios: tuple[str, ...]
    notas: str


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def avisos_de_tema(tema: str, ambitos: Mapping[str, str | None]) -> list[str]:
    """Lo que el operador debe ver antes de confirmar: tema electoral o sin ámbito."""
    ambito = ambitos.get(tema) or ""
    if not ambito.strip():
        return [f"El tema «{tema}» no tiene ámbito: ¿es una propuesta de gobierno o discurso?"]
    if "electoral" in _sin_acentos(ambito):
        return [f"El tema «{tema}» es electoral: la estrategia electoral se queda en afirmaciones."]
    return []


def validar(
    e: EntradaPropuesta,
    leidas: Sequence[AfirmacionPorConsolidar],
    *,
    temas: Collection[str],
    concreciones: Collection[str],
) -> PropuestaNueva:
    errores: list[str] = []
    pedidas = tuple(dict.fromkeys(e.afirmaciones))
    por_clave = {a.clave: a for a in leidas}
    if not pedidas:
        errores.append("afirmaciones: elige al menos una")
    faltan = [k for k in pedidas if k not in por_clave]
    if faltan:
        errores.append(f"afirmaciones: no existen o no están vigentes: {', '.join(faltan)}")
    elegidas = [por_clave[k] for k in pedidas if k in por_clave]
    if len({a.actor for a in elegidas}) > 1:
        errores.append("afirmaciones: deben ser del mismo actor")
    otras = [a.clave for a in elegidas if a.tipo not in TIPOS_PROPUESTA]
    if otras:
        errores.append(f"afirmaciones: solo propuestas o compromisos ({', '.join(otras)} no lo son)")
    ligadas = [a.clave for a in elegidas if a.ligada]
    if ligadas:
        errores.append(f"afirmaciones: ya están en una propuesta: {', '.join(ligadas)}")
    descripcion = " ".join(e.descripcion.split())
    if not DESCRIPCION_MINIMA <= len(descripcion) <= DESCRIPCION_MAXIMA:
        errores.append(f"descripcion: de {DESCRIPCION_MINIMA} a {DESCRIPCION_MAXIMA} caracteres")
    if e.tema not in temas:
        errores.append(f"tema: «{e.tema}» no está en el catálogo")
    if e.concrecion not in concreciones:
        errores.append(f"concrecion: «{e.concrecion}» no está en el catálogo")
    if not e.es_de_gobierno:
        errores.append(
            "es_de_gobierno: confirma que es una propuesta de gobierno (si no, se queda en afirmaciones)"
        )
    if errores:
        raise ConsolidacionInvalida(errores)
    return PropuestaNueva(
        actor=elegidas[0].actor,
        afirmaciones=pedidas,
        descripcion=descripcion,
        tema=e.tema,
        concrecion=e.concrecion,
        municipios=tuple(sorted({m for a in elegidas for m in a.municipios})),
        notas=e.notas.strip(),
    )


def siguiente_id(anio: int, existentes: Iterable[str]) -> str:
    """`prop-<año>-<nnnn>`: sin nombres de actores y sin chocar con los del prototipo (`prop-<actor>-nn`)."""
    numeros = [int(m["n"]) for x in existentes if (m := _ID.fullmatch(x)) and int(m["anio"]) == anio]
    return f"prop-{anio}-{max(numeros, default=0) + 1:04d}"
