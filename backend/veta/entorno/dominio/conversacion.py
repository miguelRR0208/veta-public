"""Conversación pública del Módulo 3 (E9, sesión 1): código puro, sin base de datos.

Menciones (RF-M3-01), narrativas (RF-M3-02), señal de posible actividad coordinada (RF-M3-05), matriz actor ×
tema (RF-M3-13), base de cálculo y comparabilidad entre actores (RF-G-10).

Todo esto describe a **quien publica**, nunca a la población: no es encuesta ni medición de opinión (R10).
Cada conteo lleva sus absolutos, sus documentos y el medio propio aparte (R8, R11). Se usan los tipos de
afirmación del catálogo tal cual (decisión del 11 nov: el SRS se quedó atrás con sus cuatro tipos).

Una mención es una afirmación vigente de un actor. «Lo que dice» un actor son sus afirmaciones; «lo que dicen
de» un actor son las afirmaciones de otros que lo tienen como blanco o lo mencionan. La fecha es la de
publicación del documento, como en E5 y E10.
"""

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

# Tipos de afirmación que, sin estar consolidados en una propuesta, cuentan como «propuesta por consolidar»
# para no decir «nadie propone X» cuando sí hubo una propuesta capturada (R11; decisión del 11 nov).
TIPOS_PROPUESTA = frozenset({"propuesta", "compromiso"})


@dataclass(frozen=True)
class Mencion:
    clave: str  # afirmacion_id
    actor: str  # clave del actor que habla
    tipo: str  # tipo de afirmación (catálogo)
    tema: str
    concrecion: str
    fecha: date  # publicación del documento
    documento: str  # doc_id
    fuente: str  # tipo de documento: prensa, video, legislativo…
    medio_propio: bool
    subtema: str = ""
    blancos: tuple[str, ...] = ()  # claves de blanco, ya separadas (un ataque a «pri;pan» son dos)
    sobre: tuple[str, ...] = ()  # actores a los que va o que menciona
    municipios: tuple[str, ...] = ()  # cvegeo


def semana(fecha: date) -> date:
    """Lunes de la semana (lunes a domingo) de una fecha."""
    return fecha - timedelta(days=fecha.weekday())


def mes(fecha: date) -> str:
    return f"{fecha.year:04d}-{fecha.month:02d}"


# --- conteos


@dataclass(frozen=True)
class Conteo:
    afirmaciones: int
    documentos: int
    afirmaciones_medio_propio: int
    documentos_medio_propio: int
    claves: tuple[str, ...]  # afirmaciones que sostienen el conteo

    @property
    def independientes(self) -> int:
        return self.afirmaciones - self.afirmaciones_medio_propio


def conteo_de(menciones: Iterable[Mencion]) -> Conteo:
    lista = list(menciones)
    propias = [m for m in lista if m.medio_propio]
    return Conteo(
        afirmaciones=len(lista),
        documentos=len({m.documento for m in lista}),
        afirmaciones_medio_propio=len(propias),
        documentos_medio_propio=len({m.documento for m in propias}),
        claves=tuple(sorted(m.clave for m in lista)),
    )


def agrupar[K: Hashable](
    menciones: Iterable[Mencion], llaves: Callable[[Mencion], Iterable[K]]
) -> dict[K, list[Mencion]]:
    grupos: dict[K, list[Mencion]] = defaultdict(list)
    for m in menciones:
        for k in dict.fromkeys(llaves(m)):
            grupos[k].append(m)
    return dict(grupos)


def contar[K: Hashable](
    menciones: Iterable[Mencion], llaves: Callable[[Mencion], Iterable[K]]
) -> dict[K, Conteo]:
    """Conteo por llave; una mención cuenta una vez en cada llave que devuelve (municipios, blancos…)."""
    return {k: conteo_de(v) for k, v in agrupar(menciones, llaves).items()}


def lo_que_dice(menciones: Iterable[Mencion], actor: str) -> list[Mencion]:
    return [m for m in menciones if m.actor == actor]


def lo_que_dicen_de(menciones: Iterable[Mencion], actor: str) -> list[Mencion]:
    return [m for m in menciones if m.actor != actor and actor in m.sobre]


@dataclass(frozen=True)
class PorBlanco:
    afirmaciones: int
    blancos: dict[str, int]


def por_blanco(
    menciones: Iterable[Mencion], tipos: Collection[str] = ("ataque", "defensa")
) -> dict[tuple[str, str], PorBlanco]:
    """Ataques y defensas por actor y tipo, con cuántas afirmaciones van a cada blanco."""
    grupos = agrupar((m for m in menciones if m.tipo in tipos), lambda m: [(m.actor, m.tipo)])
    return {
        k: PorBlanco(len(v), dict(Counter(b for m in v for b in dict.fromkeys(m.blancos))))
        for k, v in grupos.items()
    }


# --- matriz actor × tema (RF-M3-13)


@dataclass(frozen=True)
class PropuestaTema:
    clave: str
    actor: str
    tema: str
    concrecion: str


@dataclass(frozen=True)
class Celda:
    afirmaciones: int
    documentos: int
    afirmaciones_medio_propio: int
    propuestas: int
    por_consolidar: tuple[str, ...]  # afirmaciones de tipo propuesta sin propuesta consolidada
    concrecion: str | None  # la mayor entre propuestas y por consolidar; None si no propone

    @property
    def propone(self) -> bool:
        return self.propuestas > 0 or bool(self.por_consolidar)


def matriz_temas(
    menciones: Iterable[Mencion],
    propuestas: Iterable[PropuestaTema],
    ligadas: Collection[str],
    orden_concrecion: Mapping[str, int],
    tipos_propuesta: Collection[str] = TIPOS_PROPUESTA,
) -> dict[str, dict[str, Celda]]:
    """Tema → actor → celda. `ligadas` son las afirmaciones que ya forman parte de una propuesta."""
    por_celda = agrupar(menciones, lambda m: [(m.tema, m.actor)])
    props = agrupar_propuestas(propuestas)
    matriz: dict[str, dict[str, Celda]] = defaultdict(dict)
    for tema, actor in sorted(set(por_celda) | set(props)):
        afs = por_celda.get((tema, actor), [])
        mias = props.get((tema, actor), [])
        sueltas = [m for m in afs if m.tipo in tipos_propuesta and m.clave not in ligadas]
        niveles = [p.concrecion for p in mias] + [m.concrecion for m in sueltas]
        conteo = conteo_de(afs)
        matriz[tema][actor] = Celda(
            afirmaciones=conteo.afirmaciones,
            documentos=conteo.documentos,
            afirmaciones_medio_propio=conteo.afirmaciones_medio_propio,
            propuestas=len(mias),
            por_consolidar=tuple(sorted(m.clave for m in sueltas)),
            concrecion=max(niveles, key=lambda x: orden_concrecion.get(x, 0)) if niveles else None,
        )
    return dict(matriz)


def agrupar_propuestas(propuestas: Iterable[PropuestaTema]) -> dict[tuple[str, str], list[PropuestaTema]]:
    grupos: dict[tuple[str, str], list[PropuestaTema]] = defaultdict(list)
    for p in propuestas:
        grupos[(p.tema, p.actor)].append(p)
    return dict(grupos)


def clasificar_temas(
    matriz: Mapping[str, Mapping[str, Celda]],
    *,
    contendientes: Sequence[str],
    candidato: str,
    temas_con_ambito: Collection[str],
    excluidos_vacio: Collection[str],
    minimo_exclusivo: int,
) -> dict[str, tuple[str, ...]]:
    """Etiquetas de cada tema entre los contendientes: `exclusivo` (solo uno habla, con al menos
    `minimo_exclusivo` afirmaciones), `disputado` (el candidato y al menos un rival proponen) y `vacio`
    (alguien habla, nadie propone; solo temas con ámbito y no excluidos). Mismo criterio que E5."""
    resultado: dict[str, tuple[str, ...]] = {}
    for tema, celdas in matriz.items():
        propias = {a: celdas[a] for a in contendientes if a in celdas}
        hablan = [a for a, x in propias.items() if x.afirmaciones > 0]
        proponen = {a for a, x in propias.items() if x.propone}
        etiquetas: list[str] = []
        if (
            len(contendientes) >= 2
            and len(hablan) == 1
            and propias[hablan[0]].afirmaciones >= minimo_exclusivo
        ):
            etiquetas.append("exclusivo")
        if candidato in proponen and proponen - {candidato}:
            etiquetas.append("disputado")
        if hablan and not proponen and tema in temas_con_ambito and tema not in excluidos_vacio:
            etiquetas.append("vacio")
        resultado[tema] = tuple(etiquetas)
    return resultado


# --- narrativas (RF-M3-02)


@dataclass(frozen=True)
class PuntoNarrativa:
    mes: str
    conteo: Conteo
    cambio: int | None  # afirmaciones contra el mes anterior; None en el primero


def _meses(desde: date, hasta: date) -> list[str]:
    meses, y, m = [], desde.year, desde.month
    while (y, m) <= (hasta.year, hasta.month):
        meses.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return meses


def narrativa_mensual(
    menciones: Iterable[Mencion], desde: date, hasta: date
) -> dict[tuple[str, str], list[PuntoNarrativa]]:
    """(actor, tema) → un punto por mes del periodo, con los meses sin menciones en cero."""
    meses = _meses(desde, hasta)
    grupos = agrupar((m for m in menciones if desde <= m.fecha <= hasta), lambda m: [(m.actor, m.tema)])
    series: dict[tuple[str, str], list[PuntoNarrativa]] = {}
    for llave, lista in sorted(grupos.items()):
        por_mes = agrupar(lista, lambda m: [mes(m.fecha)])
        puntos: list[PuntoNarrativa] = []
        for x in meses:
            conteo = conteo_de(por_mes.get(x, []))
            anterior = puntos[-1].conteo.afirmaciones if puntos else None
            puntos.append(
                PuntoNarrativa(x, conteo, None if anterior is None else conteo.afirmaciones - anterior)
            )
        series[llave] = puntos
    return series


_GUIONES = str.maketrans({"–": "-", "—": "-", "‐": "-"})


def normalizar_subtema(texto: str) -> str:
    """Minúsculas, sin acentos, un solo espacio y sin puntuación al final:
    «Fondo  Minero.» = «fondo minero»."""
    sin_acentos = "".join(
        ch for ch in unicodedata.normalize("NFKD", texto.translate(_GUIONES)) if not unicodedata.combining(ch)
    )
    return re.sub(r"\s+", " ", sin_acentos.lower()).strip().strip(".,;:")


@dataclass(frozen=True)
class Encuadre:
    actor: str
    subtema: str  # normalizado
    variantes: tuple[str, ...]  # como se escribió
    temas: tuple[str, ...]
    conteo: Conteo
    primera: date
    ultima: date


def encuadres(menciones: Iterable[Mencion], minimo: int) -> list[Encuadre]:
    """Subtemas (encuadres) que un mismo actor repite al menos `minimo` veces, tras normalizarlos."""
    grupos = agrupar(
        (m for m in menciones if normalizar_subtema(m.subtema)),
        lambda m: [(m.actor, normalizar_subtema(m.subtema))],
    )
    salida = [
        Encuadre(
            actor=actor,
            subtema=subtema,
            variantes=tuple(sorted({m.subtema for m in lista})),
            temas=tuple(sorted({m.tema for m in lista})),
            conteo=conteo_de(lista),
            primera=min(m.fecha for m in lista),
            ultima=max(m.fecha for m in lista),
        )
        for (actor, subtema), lista in grupos.items()
        if len(lista) >= minimo
    ]
    return sorted(salida, key=lambda e: (-e.conteo.afirmaciones, e.actor, e.subtema))


# --- base de cálculo y comparabilidad (RF-G-10)


@dataclass(frozen=True)
class Base:
    actor: str
    documentos: int
    afirmaciones: int
    documentos_medio_propio: int
    primera: date | None
    ultima: date | None
    fuentes: tuple[tuple[str, int], ...]  # (tipo de documento, documentos)


def base_calculo(menciones: Iterable[Mencion], actor: str) -> Base:
    propias = lo_que_dice(menciones, actor)
    documentos: dict[str, Mencion] = {}
    for m in propias:
        documentos.setdefault(m.documento, m)
    fuentes = Counter(m.fuente for m in documentos.values())
    return Base(
        actor=actor,
        documentos=len(documentos),
        afirmaciones=len(propias),
        documentos_medio_propio=sum(m.medio_propio for m in documentos.values()),
        primera=min((m.fecha for m in propias), default=None),
        ultima=max((m.fecha for m in propias), default=None),
        fuentes=tuple(sorted(fuentes.items())),
    )


@dataclass(frozen=True)
class Comparabilidad:
    comparable: bool
    motivos: tuple[str, ...]  # pocos_documentos, fuentes_distintas
    texto: str


def comparabilidad(
    bases: Sequence[Base], minimo_documentos: int, nombres: Mapping[str, str] | None = None
) -> Comparabilidad:
    """Se compara siempre, con todas las fuentes (decisión del 11 nov); si las bases no son parejas, se dice
    por qué: algún actor no llega al mínimo de documentos o los tipos de fuente no son los mismos."""
    nombre = (nombres or {}).get
    pocos = [b for b in bases if b.documentos < minimo_documentos]
    tipos = {tuple(f for f, _ in b.fuentes) for b in bases if b.documentos}
    motivos: list[str] = []
    partes: list[str] = []
    if pocos:
        motivos.append("pocos_documentos")
        detalle = ", ".join(f"{nombre(b.actor, b.actor)} tiene {b.documentos}" for b in pocos)
        partes.append(f"no todos llegan a {minimo_documentos} documentos ({detalle})")
    if len(tipos) > 1:
        motivos.append("fuentes_distintas")
        detalle = "; ".join(
            f"{nombre(b.actor, b.actor)}: {', '.join(f for f, _ in b.fuentes)}" for b in bases if b.documentos
        )
        partes.append(f"las fuentes no son las mismas ({detalle})")
    if not motivos:
        return Comparabilidad(True, (), "Bases comparables: mismas fuentes y suficientes documentos.")
    return Comparabilidad(False, tuple(motivos), "Comparación desigual: " + "; ".join(partes) + ".")


# --- posible actividad coordinada (RF-M3-05): solo se marca para revisión; nunca responde ni interactúa


@dataclass(frozen=True)
class DocumentoGrupo:
    documento: str
    grupo: str  # grupo de boletín (mismo texto)
    medio: str
    medio_propio: bool
    fecha: date


@dataclass(frozen=True)
class SenalCoordinada:
    grupo: str
    desde: date
    hasta: date
    medios: tuple[str, ...]  # independientes
    medios_propios: tuple[str, ...]
    documentos: tuple[str, ...]


def senales_coordinadas(
    documentos: Iterable[DocumentoGrupo], minimo_medios: int, dias: int
) -> list[SenalCoordinada]:
    """Un mismo texto en al menos `minimo_medios` medios independientes distintos dentro de `dias` días. El
    medio propio se muestra aparte y no completa el mínimo (R8). Una señal por grupo: su mejor ventana."""
    senales: list[SenalCoordinada] = []
    grupos: dict[str, list[DocumentoGrupo]] = defaultdict(list)
    for d in documentos:
        grupos[d.grupo].append(d)
    for grupo, docs in sorted(grupos.items()):
        docs.sort(key=lambda d: (d.fecha, d.documento))
        mejor: list[DocumentoGrupo] = []
        for i, primero in enumerate(docs):
            ventana = [d for d in docs[i:] if d.fecha <= primero.fecha + timedelta(days=dias)]
            if len(_independientes(ventana)) > len(_independientes(mejor)):
                mejor = ventana
        if len(_independientes(mejor)) >= minimo_medios:
            senales.append(
                SenalCoordinada(
                    grupo=grupo,
                    desde=mejor[0].fecha,
                    hasta=max(d.fecha for d in mejor),
                    medios=tuple(sorted(_independientes(mejor))),
                    medios_propios=tuple(sorted({d.medio for d in mejor if d.medio_propio})),
                    documentos=tuple(sorted(d.documento for d in mejor)),
                )
            )
    return senales


def _independientes(docs: Iterable[DocumentoGrupo]) -> set[str]:
    return {d.medio for d in docs if not d.medio_propio}
