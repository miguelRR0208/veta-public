"""Marcas de revisión del Módulo 3 (E9, sesión 2; RF-M3-05): posible desinformación y posible actividad
coordinada. Código puro.

Solo se marca para que una persona lo revise: VETA nunca responde, comenta ni interactúa con nada (R6, R7). La
nota dice por qué se marcó, sin nombres ni datos de personas (R2, R4).
"""

from collections.abc import Collection
from dataclasses import dataclass

# Qué se puede marcar: una afirmación, un documento, un grupo de boletín (mismo texto en varios medios) o un
# anuncio. La clave es la de negocio de cada uno (afirmacion_id, doc_id, grupo, anuncio_id).
OBJETOS_MARCA = ("afirmacion", "documento", "grupo_boletin", "anuncio")
NOTA_MAXIMA = 1000
ESTADOS = ("marcada", "descartada")
AVISO_NOTA = (
    "La nota explica por qué se marcó; no escribas nombres ni datos de personas (R2, R4). Marcar no responde "
    "ni interactúa con nada: solo deja el caso para revisión humana (R6, R7)."
)


class MarcaInvalida(ValueError):
    def __init__(self, errores: list[str]) -> None:
        super().__init__("; ".join(errores))
        self.errores = errores


@dataclass(frozen=True)
class EntradaMarca:
    tipo: str
    motivo: str
    objeto_tipo: str
    objeto_clave: str
    nota: str = ""


def validar(e: EntradaMarca, tipos: Collection[str], motivos: Collection[str]) -> EntradaMarca:
    errores = []
    if e.tipo not in tipos:
        errores.append(f"Tipo de marca desconocido: «{e.tipo}»")
    if e.motivo not in motivos:
        errores.append(f"Motivo desconocido: «{e.motivo}»")
    if e.objeto_tipo not in OBJETOS_MARCA:
        errores.append(f"No se puede marcar un «{e.objeto_tipo}»; solo {', '.join(OBJETOS_MARCA)}")
    if not e.objeto_clave.strip():
        errores.append("Falta qué se marca")
    nota = e.nota.strip()
    if len(nota) > NOTA_MAXIMA:
        errores.append(f"La nota pasa de {NOTA_MAXIMA} caracteres")
    if errores:
        raise MarcaInvalida(errores)
    return EntradaMarca(e.tipo, e.motivo, e.objeto_tipo, e.objeto_clave.strip(), nota)
