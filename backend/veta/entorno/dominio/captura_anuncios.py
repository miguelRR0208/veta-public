"""Captura manual de anuncios de la Biblioteca de Anuncios de Meta (E9, sesión 2; ADR-028, RF-M3-11, M-06).

Código puro. Solo lo que la Biblioteca publica del anuncio (id, página, «Pagado por», fechas, rango de gasto,
plataformas) y un resumen del mensaje escrito por el operador. Nunca demografía, alcance ni impresiones, ni
datos de quienes lo ven o comentan (R4, R5); sin capturas de pantalla en el MVP.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from urllib.parse import urlparse

RESUMEN_MAXIMO = 1000
AVISO = (
    "Captura solo lo que la Biblioteca publica del anuncio y un resumen del mensaje. No anotes demografía, "
    "alcance ni impresiones, ni datos de quienes lo ven o comentan (R4, R5)."
)
_ID = re.compile(r"\d{5,25}")
_MONEDA = re.compile(r"[A-Z]{3}")
_DOMINIOS = ("facebook.com", "www.facebook.com", "m.facebook.com")


class AnuncioInvalido(ValueError):
    def __init__(self, errores: list[str]) -> None:
        super().__init__("; ".join(errores))
        self.errores = errores


@dataclass(frozen=True)
class CatalogosAnuncio:
    actores: frozenset[str]
    temas: frozenset[str]
    plataformas: frozenset[str]


@dataclass(frozen=True)
class EntradaAnuncio:
    anuncio_id: str
    actor: str
    anunciante: str
    fecha_inicio: date
    resumen: str
    url_biblioteca: str
    plataformas: tuple[str, ...]
    capturado_en: date
    pagado_por: str = ""
    fecha_fin: date | None = None  # vacía: seguía activo al capturarlo
    gasto_minimo: Decimal | None = None
    gasto_maximo: Decimal | None = None  # vacío con mínimo: rango sin tope («más de …»)
    moneda: str = "MXN"
    tema: str | None = None
    notas: str = ""


def validar(e: EntradaAnuncio, cat: CatalogosAnuncio, *, hoy: date) -> list[str]:
    errores = []
    if not _ID.fullmatch(e.anuncio_id.strip()):
        errores.append("anuncio_id: es el número de identificación del anuncio en la Biblioteca")
    if e.actor not in cat.actores:
        errores.append(f"actor: «{e.actor}» no es un actor activo del catálogo")
    if not e.anunciante.strip():
        errores.append("anunciante: falta la página que lo publica")
    if e.fecha_inicio > hoy or e.capturado_en > hoy:
        errores.append("fechas: no puede haber fechas futuras")
    if e.fecha_fin is not None and e.fecha_fin < e.fecha_inicio:
        errores.append("fecha_fin: termina antes de empezar")
    if e.capturado_en < e.fecha_inicio:
        errores.append("capturado_en: es anterior al inicio del anuncio")
    if e.gasto_minimo is None and e.gasto_maximo is not None:
        errores.append("gasto: con máximo hace falta el mínimo del rango")
    if e.gasto_minimo is not None and e.gasto_minimo < 0:
        errores.append("gasto: no puede ser negativo")
    if e.gasto_minimo is not None and e.gasto_maximo is not None and e.gasto_maximo < e.gasto_minimo:
        errores.append("gasto: el máximo es menor que el mínimo")
    if not _MONEDA.fullmatch(e.moneda):
        errores.append("moneda: tres letras mayúsculas (MXN, USD)")
    if e.tema is not None and e.tema not in cat.temas:
        errores.append(f"tema: «{e.tema}» no está en el catálogo de temas")
    resumen = e.resumen.strip()
    if not resumen:
        errores.append("resumen: escribe de qué trata el mensaje")
    elif len(resumen) > RESUMEN_MAXIMO:
        errores.append(f"resumen: pasa de {RESUMEN_MAXIMO} caracteres")
    url = urlparse(e.url_biblioteca.strip())
    if url.scheme != "https" or url.hostname not in _DOMINIOS or not url.path.startswith("/ads/library"):
        errores.append("url_biblioteca: debe ser la liga https://www.facebook.com/ads/library/… del anuncio")
    if not e.plataformas:
        errores.append("plataformas: elige al menos una (las que muestra la Biblioteca)")
    fuera = [p for p in e.plataformas if p not in cat.plataformas]
    if fuera:
        errores.append(f"plataformas: {', '.join(fuera)} no están en el catálogo")
    return errores


def limpiar(e: EntradaAnuncio) -> EntradaAnuncio:
    return EntradaAnuncio(
        anuncio_id=e.anuncio_id.strip(),
        actor=e.actor,
        anunciante=e.anunciante.strip(),
        fecha_inicio=e.fecha_inicio,
        resumen=e.resumen.strip(),
        url_biblioteca=e.url_biblioteca.strip(),
        plataformas=tuple(dict.fromkeys(e.plataformas)),
        capturado_en=e.capturado_en,
        pagado_por=e.pagado_por.strip(),
        fecha_fin=e.fecha_fin,
        gasto_minimo=e.gasto_minimo,
        gasto_maximo=e.gasto_maximo,
        moneda=e.moneda,
        tema=e.tema,
        notas=e.notas.strip(),
    )
