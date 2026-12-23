"""Lotes de captura: documentos completos agrupados en unas `palabras_lote` palabras (portado de
`recoleccion/4_lotes/l1_armar_lotes.py`).

- Cada documento entra completo en un solo lote; uno largo puede ocupar un lote para él solo.
- Nada entra dos veces: un documento ya leído con texto no vuelve. Un titular que entró sin texto vuelve a
  entrar cuando ya tiene texto (por ejemplo, tras la lectura manual).
- Los titulares sin texto (protagonista sin texto) van al final del último lote de la corrida, con 0
  palabras, y solo si la corrida arma al menos un lote con texto.

La selección es genérica (actores y niveles de relevancia): con los parámetros del prototipo reproduce sus
lecturas de prensa (aspirante: protagonista o mencionado) y de rivales (rivales: protagonista). VETA lee cada
documento una sola vez con todos los actores de la campaña (decisión del 9 nov 2026).
"""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from veta.entorno.dominio.depuracion import PROTAGONISTA_SIN_TEXTO
from veta.entorno.dominio.fragmentos import Fragmento

TITULAR = "titular"


@dataclass(frozen=True)
class DocumentoParaLote:
    doc_id: str
    niveles: Mapping[str, str]  # nivel de relevancia por actor
    representante: bool
    tiene_texto: bool
    palabras: int
    # E11: la trajo una búsqueda de demanda por municipio y tema; entra aunque no nombre a un actor
    por_demanda: bool = False


@dataclass
class Lote:
    documentos: list[tuple[str, int]] = field(default_factory=list)  # (doc_id, palabras)
    titulares: list[str] = field(default_factory=list)

    @property
    def palabras(self) -> int:
        return sum(p for _, p in self.documentos)


def seleccionar(
    docs: Sequence[DocumentoParaLote],
    *,
    actores: Collection[str],
    niveles: Collection[str],
    ya_leidos_con_texto: Collection[str],
    ya_en_lote: Collection[str],
) -> tuple[list[DocumentoParaLote], list[DocumentoParaLote]]:
    """(documentos con texto que entran, titulares sin texto que entran)."""
    con_texto = [
        d
        for d in docs
        if d.doc_id not in ya_leidos_con_texto
        and d.representante
        and d.tiene_texto
        and (d.por_demanda or any(d.niveles.get(a) in niveles for a in actores))
    ]
    titulares = [
        d
        for d in docs
        if d.doc_id not in ya_en_lote and any(d.niveles.get(a) == PROTAGONISTA_SIN_TEXTO for a in actores)
    ]
    return con_texto, titulares


def empaquetar(piezas: Iterable[tuple[str, int]], titulares: Sequence[str], palabras_lote: int) -> list[Lote]:
    """Llena cada lote hasta que la siguiente pieza lo pasaría de `palabras_lote`."""
    lotes: list[Lote] = []
    actual = Lote()
    for doc_id, palabras in piezas:
        if actual.documentos and actual.palabras + palabras > palabras_lote:
            lotes.append(actual)
            actual = Lote()
        actual.documentos.append((doc_id, palabras))
    if actual.documentos:
        actual.titulares = list(titulares)
        lotes.append(actual)
    return lotes


def numerar(titulo: str, texto: str) -> list[Fragmento]:
    """Fragmentos de una nota: el titular y un `§n` por párrafo no vacío (el «minuto» de un texto)."""
    fragmentos = [Fragmento(TITULAR, titulo.strip(), 1, False)]
    parrafos = [x.strip() for x in texto.splitlines() if x.strip()]
    fragmentos += [Fragmento(f"§{i}", x, i + 1, False) for i, x in enumerate(parrafos, 1)]
    return fragmentos


_ID_VETA = re.compile(r"(?P<tipo>[a-z]+)-(?P<anio>\d{4})-(?P<n>\d{4})")


def siguiente_lote_id(tipo: str, anio: int, existentes: Iterable[str]) -> str:
    """Ids de VETA: `<tipo>-<año>-<nnnn>` (con guiones). No chocan con los del prototipo (`prensa_001`), así
    que las afirmaciones (`<lote>-<nnn>`) tampoco."""
    numeros = [
        int(m["n"])
        for x in existentes
        if (m := _ID_VETA.fullmatch(x)) and m["tipo"] == tipo and int(m["anio"]) == anio
    ]
    return f"{tipo}-{anio}-{max(numeros, default=0) + 1:04d}"


# --- E10, sesión 2: de la pieza recolectada al lote y a `oro.documento`

# Mecanismo de recolección (D-58) → tipo de lote (D-63). Cada tipo se empaqueta aparte, como el prototipo
# (prensa, videos y trayectoria iban en lotes distintos).
TIPO_DE_LOTE = {
    "google_news": "prensa",
    "wordpress": "prensa",
    "lectura_manual": "prensa",
    "youtube": "video",
    "archivo_propio": "archivo",
    "sitl": "trayectoria",
    "gaceta": "trayectoria",
}
# Tipo de lote → tipo de documento (D-07) y formato por omisión (D-08). La prensa toma su formato del tipo de
# pieza que calculó la depuración; video y archivos propios lo afinan en la sesión 4 con su ficha.
TIPO_DE_DOCUMENTO = {"prensa": "prensa", "video": "video", "trayectoria": "legislativo", "archivo": "otro"}
FORMATO_POR_OMISION = {
    "prensa": "nota",
    "video": "entrevista",
    "trayectoria": "registro_oficial",
    "archivo": "contenido_propio",
}
_FORMATO_DE_PIEZA = {"columna": "columna", "entrevista": "entrevista"}


def tipo_de_lote(mecanismo: str) -> str:
    try:
        return TIPO_DE_LOTE[mecanismo]
    except KeyError as error:
        raise ValueError(f"Mecanismo sin tipo de lote: {mecanismo!r}") from error


def formato_de_documento(tipo_lote: str, tipo_pieza: str | None) -> str:
    if tipo_lote == "prensa" and tipo_pieza in _FORMATO_DE_PIEZA:
        return _FORMATO_DE_PIEZA[tipo_pieza]
    return FORMATO_POR_OMISION[tipo_lote]


# E10, sesión 4: formato con la ficha del video o del archivo propio. Audio y video siguen al prototipo
# (`v1_tablas_veta`): `contenido_propio` si así se marcó, `podcast` si el canal o el título lo dicen, si no
# `entrevista`. Un documento propio toma el formato de su tipo cuando existe en D-08; si no, `nota`.
_PODCAST = re.compile(r"podcast|episodio|\bep\s?\d|temporada", re.IGNORECASE)
_FORMATO_DOCUMENTO_PROPIO = {
    "columna": "columna",
    "entrevista": "entrevista",
    "contenido_propio": "contenido_propio",
}


def formato_de_ficha(tipo: str, texto: str, *, es_audio: bool) -> str:
    if es_audio:
        if tipo == "contenido_propio":
            return "contenido_propio"
        return "podcast" if _PODCAST.search(texto) else "entrevista"
    return _FORMATO_DOCUMENTO_PROPIO.get(tipo, "nota")


def usa_relevancia(tipo_lote: str) -> bool:
    """Solo la prensa se filtra por relevancia; videos, archivos y registros oficiales los eligió el operador
    (bandeja, carga) o son del actor por definición (SITL), así que entran todos los que tienen texto."""
    return tipo_lote == "prensa"
