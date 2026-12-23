"""Trayectoria capturada a mano (IC-06) y pistas (E8, sesión 5; RF-M3-16): código puro.

- **Registro con fuente:** cargos, comisiones, iniciativas, puntos de acuerdo o votaciones que el
  operador encontró en una fuente oficial (Senado, Congreso local, cabildos, Periódico Oficial). Con la URL
  de la fuente entra `verificado`.
- **Pista:** lo que una nota o un video dice que hizo un actor. Entra «por verificar fuente», sin URL,
  ligada a la afirmación de la que sale, y no cuenta como trayectoria oficial hasta que alguien le pone su
  fuente (restricción `trayectoria_verificada_con_fuente`; decisión del 9 nov 2026). Nada se completa de
  memoria.
- La autoría (propia o adhesión) solo aplica a iniciativas y puntos de acuerdo; el sentido del voto, solo a
  votaciones, y ahí es obligatorio.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from veta.entorno.dominio.captura import CapturaInvalida

__all__ = ["CapturaInvalida"]

TIPOS_CON_AUTORIA = ("iniciativa", "punto_acuerdo")
URL = re.compile(r"^https?://\S+$")


@dataclass(frozen=True)
class EntradaTrayectoria:
    actor: str
    fecha: date
    tipo: str
    descripcion: str
    fuente_oficial_url: str = ""
    autoria: str | None = None
    resultado: str = ""
    sentido_voto: str | None = None
    pista_de: str | None = None  # afirmacion_id de la que sale la pista (sin fuente)
    notas: str = ""

    @property
    def es_pista(self) -> bool:
        return not self.fuente_oficial_url.strip()


@dataclass(frozen=True)
class CatalogosTrayectoria:
    actores: frozenset[str]
    tipos: frozenset[str]
    autorias: frozenset[str]
    sentidos: frozenset[str]


def evaluar(
    e: EntradaTrayectoria, c: CatalogosTrayectoria, *, hoy: date, afirmacion_existe: bool
) -> list[str]:
    errores: list[str] = []
    if e.actor not in c.actores:
        errores.append(f"actor: «{e.actor}» no está en el catálogo")
    if e.tipo not in c.tipos:
        errores.append(f"tipo: «{e.tipo}» no está en el catálogo")
    if e.fecha > hoy:
        errores.append("fecha: es posterior a hoy")
    if not e.descripcion.strip():
        errores.append("descripcion: falta")
    url = e.fuente_oficial_url.strip()
    if url and not URL.match(url):
        errores.append("fuente_oficial_url: debe empezar con http:// o https://")
    if e.es_pista:
        if not e.pista_de:
            errores.append("fuente: sin fuente oficial es una pista y debe decir de qué afirmación sale")
        elif not afirmacion_existe:
            errores.append(f"pista_de: la afirmación «{e.pista_de}» no existe")
    if e.autoria is not None:
        if e.autoria not in c.autorias:
            errores.append(f"autoria: «{e.autoria}» no está en el catálogo")
        elif e.tipo not in TIPOS_CON_AUTORIA:
            errores.append("autoria: solo aplica a iniciativas y puntos de acuerdo")
    if e.tipo == "votacion" and e.sentido_voto is None:
        errores.append("sentido_voto: una votación necesita el sentido del voto")
    if e.sentido_voto is not None:
        if e.sentido_voto not in c.sentidos:
            errores.append(f"sentido_voto: «{e.sentido_voto}» no está en el catálogo")
        elif e.tipo != "votacion":
            errores.append("sentido_voto: solo aplica a votaciones")
    return errores


def estado(e: EntradaTrayectoria) -> str:
    return "por_verificar_fuente" if e.es_pista else "verificado"


def siguiente_id(actor: str, existentes: Iterable[str]) -> str:
    """`m-<actor>-nnnn`: los registros capturados a mano no chocan con los del paquete ni con los del SITL."""
    patron = re.compile(rf"^m-{re.escape(actor)}-(\d+)$")
    usados = [int(m.group(1)) for x in existentes if (m := patron.match(x))]
    return f"m-{actor}-{max(usados, default=0) + 1:04d}"


def validar_fuente(url: str) -> list[str]:
    return [] if URL.match(url.strip()) else ["fuente_oficial_url: debe empezar con http:// o https://"]
