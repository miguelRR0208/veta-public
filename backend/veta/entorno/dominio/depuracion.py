"""Depuración de la prensa recolectada: de piezas encontradas a documentos listos para leer.

Portado de `recoleccion/1_prensa/p3_depurar.py` sin cambiar sus reglas (criterio de E10: con los mismos
textos, VETA y el prototipo dan la misma relevancia y los mismos boletines):

1. Une las piezas con la misma URL canónica (la misma nota que trajeron Google News y WordPress). Si una
   de ellas vino por la API del sitio, esa queda como la fila del documento.
2. Quita la plantilla de cada medio: una línea que se repite en `min_repeticiones_plantilla` o más notas del
   mismo dominio no es parte de la nota.
3. Relevancia por actor: protagonista (en el título, o `menciones_protagonista` menciones, o
   `menciones_con_inicio` con una en los `parrafos_inicio` primeros párrafos), mencionado (al menos una) o
   ruido (ninguna). Sin texto: protagonista sin texto si el actor está en el título; si no, por revisar.
4. Tipo de pieza: columna (nombre de columna conocido o carpeta de opinión en la URL), entrevista, encuesta
   o nota.
5. Boletines: tejas de `tejas_k` palabras. Contención de `umbral_misma_pieza` o más es la misma pieza (mismo
   grupo; se lee solo la más larga y las copias se cuentan); de `umbral_derivada` a `umbral_misma_pieza`,
   derivada (se marca, no se agrupa).

El medio propio se conserva tal como viene: se marca y se cuenta aparte, pero entra igual a la relevancia y
a los lotes (R8; decisión del usuario del 9 nov 2026).
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from veta.entorno.dominio.fragmentos import normalizar
from veta.entorno.dominio.parametros import ParametrosRecoleccion
from veta.entorno.dominio.texto import PREFIJO_PRENSA, url_canonica

PROTAGONISTA = "protagonista"
MENCIONADO = "mencionado"
RUIDO = "ruido"
PROTAGONISTA_SIN_TEXTO = "protagonista_sin_texto"
POR_REVISAR = "por_revisar"

# Estados del texto que traen cuerpo de la nota (D-59).
ESTADOS_CON_TEXTO = frozenset({"ok", "manual", "texto_corto"})

COLUMNA, ENTREVISTA, ENCUESTA, NOTA = "columna", "entrevista", "encuesta", "nota"


@dataclass(frozen=True)
class Relevancia:
    nivel: str
    menciones: int | None  # None = sin texto para contar


@dataclass(frozen=True)
class Candidato:
    """Una pieza encontrada por una búsqueda (fila de `bronce.documento_crudo`)."""

    id: str
    actores: tuple[str, ...]
    origen: str
    medio: str
    dominio: str
    medio_propio: bool
    fecha_publicacion: str
    titulo: str
    url: str
    estado_texto: str
    palabras: int | None


@dataclass
class DocumentoDepurado:
    doc_id: str
    id: str
    actores: tuple[str, ...]
    tipo_pieza: str
    medio: str
    dominio: str
    medio_propio: bool
    fecha_publicacion: str
    titulo: str
    url: str
    origenes: tuple[str, ...]
    estado_texto: str
    palabras: int | None
    texto: str
    relevancia: dict[str, Relevancia]
    grupo_boletin: str | None = None
    copias: int = 1
    medios_copia: tuple[str, ...] = ()
    representante: bool = True
    derivada_de: tuple[str, float] | None = None
    lineas_quitadas: int = 0
    _tejas: set[str] = field(default_factory=set, repr=False)


def relevancia(
    patron: re.Pattern[str] | None, titulo: str, texto: str, p: ParametrosRecoleccion
) -> Relevancia:
    en_titulo = bool(patron and patron.search(normalizar(titulo)))
    if texto:
        parrafos = [x for x in texto.splitlines() if x.strip()]
        n = len(patron.findall(normalizar(texto))) if patron else 0
        al_inicio = bool(patron and patron.search(normalizar(" ".join(parrafos[: p.parrafos_inicio]))))
        if en_titulo or n >= p.menciones_protagonista or (n >= p.menciones_con_inicio and al_inicio):
            nivel = PROTAGONISTA
        elif n >= 1:
            nivel = MENCIONADO
        else:
            nivel = RUIDO
        return Relevancia(nivel, n)
    return Relevancia(PROTAGONISTA_SIN_TEXTO if en_titulo else POR_REVISAR, None)


def tipo_pieza(titulo: str, url: str, columnas: Collection[str], p: ParametrosRecoleccion) -> str:
    """`columnas` son los nombres de columnas de opinión ya normalizados."""
    t, u = normalizar(titulo), (url or "").lower()
    carpetas = "|".join(re.escape(c) for c in p.carpetas_columna)
    if any(t == c or t.startswith(c + " ") for c in columnas) or (
        carpetas and re.search(rf"/({carpetas})/", u)
    ):
        return COLUMNA
    if ENTREVISTA in t or f"/{ENTREVISTA}" in u:
        return ENTREVISTA
    if ENCUESTA in t:
        return ENCUESTA
    return NOTA


def tejas(texto: str, k: int) -> set[str]:
    palabras = normalizar(texto).split()
    return {" ".join(palabras[i : i + k]) for i in range(max(0, len(palabras) - k + 1))}


def contencion(a: set[str], b: set[str]) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def lineas_de_plantilla(
    lineas_por_documento: Sequence[tuple[str, Sequence[str]]], minimo: int
) -> dict[str, set[str]]:
    """(dominio, líneas) de cada documento → líneas normalizadas que se repiten en `minimo` o más notas del
    mismo dominio."""
    por_dominio: dict[str, Counter[str]] = defaultdict(Counter)
    for dominio, lineas in lineas_por_documento:
        por_dominio[dominio].update({normalizar(x) for x in lineas if normalizar(x)})
    return {d: {x for x, n in c.items() if n >= minimo} for d, c in por_dominio.items()}


@dataclass
class _Fila:
    c: Candidato
    origenes: set[str]
    actores: tuple[str, ...]


def _unir_por_url(candidatos: Sequence[Candidato], origen_preferido: str) -> list[_Fila]:
    por_url: dict[str, _Fila] = {}
    sin_url: list[_Fila] = []
    for c in candidatos:
        if not c.url:
            sin_url.append(_Fila(c, {c.origen}, c.actores))
            continue
        k = url_canonica(c.url)
        previa = por_url.get(k)
        if previa is None:
            por_url[k] = _Fila(c, {c.origen}, c.actores)
            continue
        previa.origenes.add(c.origen)
        previa.actores = tuple(dict.fromkeys(previa.actores + c.actores))
        if c.origen == origen_preferido and previa.c.origen != origen_preferido:
            # La fila de la API del sitio reemplaza a la otra: conserva los orígenes, con sus actores.
            por_url[k] = _Fila(c, previa.origenes, c.actores)
    return list(por_url.values()) + sin_url


def depurar(
    candidatos: Sequence[Candidato],
    textos: Mapping[str, str],
    *,
    patrones: Mapping[str, re.Pattern[str] | None],
    columnas: Collection[str],
    nombre_de_medio: Callable[[str], str | None],
    origen_preferido: str,
    parametros: ParametrosRecoleccion,
) -> list[DocumentoDepurado]:
    """Depura las piezas de una corrida. `textos` trae el texto ya limpio por id de pieza; `patrones`, el
    patrón de cada actor cuya relevancia se calcula; `nombre_de_medio`, el nombre del catálogo para una URL
    (None si no está)."""
    p = parametros
    filas = _unir_por_url(candidatos, origen_preferido)

    crudos = {
        f.c.id: textos[f.c.id].splitlines()
        for f in filas
        if f.c.id in textos and f.c.estado_texto in ESTADOS_CON_TEXTO
    }
    plantilla = lineas_de_plantilla(
        [(f.c.dominio, crudos[f.c.id]) for f in filas if f.c.id in crudos], p.min_repeticiones_plantilla
    )

    docs: list[DocumentoDepurado] = []
    for f in filas:
        c = f.c
        texto, quitadas = "", 0
        if c.id in crudos:
            propias = plantilla.get(c.dominio, set())
            lineas = [x for x in crudos[c.id] if normalizar(x) not in propias]
            quitadas = len(crudos[c.id]) - len(lineas)
            texto = "\n".join(lineas)
        medio = nombre_de_medio(c.url) or c.medio
        largo = len(texto.split())
        docs.append(
            DocumentoDepurado(
                doc_id=PREFIJO_PRENSA + c.id,
                id=c.id,
                actores=f.actores,
                tipo_pieza=tipo_pieza(c.titulo, c.url, columnas, p),
                medio=medio,
                dominio=c.dominio,
                medio_propio=c.medio_propio,
                fecha_publicacion=c.fecha_publicacion,
                titulo=c.titulo,
                url=c.url,
                origenes=tuple(sorted(f.origenes)),
                estado_texto=c.estado_texto,
                palabras=largo if texto else c.palabras,
                texto=texto,
                relevancia={a: relevancia(pat, c.titulo, texto, p) for a, pat in patrones.items()},
                lineas_quitadas=quitadas,
                _tejas=tejas(texto, p.tejas_k) if largo >= p.min_palabras_comparar else set(),
            )
        )

    _boletines(docs, p)
    docs.sort(key=lambda d: d.fecha_publicacion)
    return docs


def _uniones(
    tejas_de: Sequence[set[str]], p: ParametrosRecoleccion
) -> tuple[list[list[int]], list[tuple[int, int, float]]]:
    """Grupos de la misma pieza (dos o más) y derivadas, por contención de tejas; sin tejas no se compara."""
    padre = list(range(len(tejas_de)))

    def raiz(i: int) -> int:
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    comparables = [i for i, t in enumerate(tejas_de) if t]
    derivadas: list[tuple[int, int, float]] = []
    for x, i in enumerate(comparables):
        for j in comparables[x + 1 :]:
            c = contencion(tejas_de[i], tejas_de[j])
            if c >= p.umbral_misma_pieza:
                padre[raiz(i)] = raiz(j)
            elif c >= p.umbral_derivada:
                derivadas.append((i, j, c))

    grupos: dict[int, list[int]] = defaultdict(list)
    for i in comparables:
        grupos[raiz(i)].append(i)
    return [m for m in grupos.values() if len(m) >= 2], derivadas


def _id_grupo(fechas_y_ids: Iterable[str]) -> str:
    return "b-" + min(fechas_y_ids)[-12:]


@dataclass(frozen=True)
class TextoComparable:
    doc_id: str
    fecha_publicacion: str  # AAAA-MM-DD
    texto: str


def grupos_de_boletin(textos: Sequence[TextoComparable], p: ParametrosRecoleccion) -> dict[str, str]:
    """doc_id → grupo de boletín, con las mismas reglas que la depuración (E9: se calcula en el momento sobre
    todos los textos de prensa, paquete incluido). Lo que no tiene copia no aparece."""
    tejas_de = [
        tejas(t.texto, p.tejas_k) if len(t.texto.split()) >= p.min_palabras_comparar else set()
        for t in textos
    ]
    grupos, _ = _uniones(tejas_de, p)
    salida: dict[str, str] = {}
    for miembros in grupos:
        gid = _id_grupo(textos[i].fecha_publicacion + textos[i].doc_id for i in miembros)
        salida.update({textos[i].doc_id: gid for i in miembros})
    return salida


def _boletines(docs: list[DocumentoDepurado], p: ParametrosRecoleccion) -> None:
    grupos, derivadas = _uniones([d._tejas for d in docs], p)
    for miembros in grupos:
        rep = max(miembros, key=lambda i: len(docs[i].texto.split()))
        gid = _id_grupo(docs[i].fecha_publicacion + docs[i].doc_id for i in miembros)
        medios = tuple(sorted({docs[i].medio for i in miembros}))
        for i in miembros:
            d = docs[i]
            d.grupo_boletin, d.copias, d.medios_copia, d.representante = gid, len(miembros), medios, i == rep
    for i, j, c in derivadas:
        docs[j].derivada_de = (docs[i].doc_id, c)
