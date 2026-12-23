"""Volumen de notas sin captura (C-38): código puro, sin base de datos.

Cuenta las notas de prensa que la recolección automática ya encontró, por semana (lunes a domingo, fecha de
publicación), según la búsqueda que las trajo: por actor, por tema y por municipio (estos dos, de las
búsquedas municipio × tema). Nadie leyó ni clasificó estas notas: que una búsqueda encuentre una nota no
prueba que la nota trate de ese actor o de ese tema, y el conteo depende de qué búsquedas existen y de cuándo
corrieron.
Es un conteo automático de notas, nunca una encuesta ni una medición de opinión (R10, R11).

El medio propio se cuenta aparte (R8): `notas` son todas y `medio_propio` cuántas de ellas son de medio
propio; los picos se calculan solo con las independientes.

Pico (ADR-019): una semana cerrada cuyas notas independientes llegan al menos a `umbral` veces el promedio de
las `semanas_previas` anteriores. Dos resguardos contra el ruido:

- `minimo` (5 por omisión): con menos notas independientes en la semana no hay pico (con 1 o 2 la regla
  dispara fácil).
- Cobertura: las semanas anteriores deben estar dentro de lo recolectado. La cobertura empieza en la primera
  semana en que el total de notas llega al mínimo; antes de eso un cero no significa «no se publicó», sino
  «no se había buscado», y compararse contra él inventaría un pico.
- Cobertura por serie: cada actor, tema o municipio empieza a contar desde su propia primera semana con el
  mínimo de notas. Las búsquedas se agregan en fechas distintas (las de municipio × tema llegaron después),
  y el salto de cuando una búsqueda empieza a correr no es un pico de la prensa.
- El total no da picos: depende de cuántas búsquedas existen, y agregar búsquedas lo sube sin que la prensa
  publique más.

La semana en curso se muestra, pero nunca es pico (está incompleta).
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

AVISO = "Conteo automático de notas, no es una encuesta"
SEMANAS_POR_OMISION = 8
SEMANAS_MINIMO, SEMANAS_MAXIMO = 4, 26


@dataclass(frozen=True)
class ReglaPico:
    umbral: Decimal = Decimal(2)
    semanas_previas: int = 2
    minimo: int = 5

    def __post_init__(self) -> None:
        if self.umbral <= 0:
            raise ValueError("El umbral del pico debe ser mayor que cero")
        if self.semanas_previas < 1:
            raise ValueError("El pico se compara contra al menos una semana anterior")
        if self.minimo < 1:
            raise ValueError("El mínimo de notas de un pico es al menos 1")


REGLA = ReglaPico()


@dataclass(frozen=True)
class Nota:
    doc_id: str
    fecha: date  # publicación (R11: no es la fecha del hecho)
    medio: str
    medio_propio: bool
    actores: frozenset[str] = frozenset()  # actores de las búsquedas que la encontraron
    temas_municipios: frozenset[tuple[str, str]] = (
        frozenset()
    )  # (tema, cvegeo) de las búsquedas municipio × tema


@dataclass(frozen=True)
class Celda:
    notas: int
    medio_propio: int
    pico: bool = False

    @property
    def independientes(self) -> int:
        return self.notas - self.medio_propio


@dataclass(frozen=True)
class Serie:
    clave: str
    notas: int  # en las semanas mostradas
    medio_propio: int
    semanas: tuple[Celda, ...]  # una por semana mostrada, en orden


@dataclass(frozen=True)
class Pico:
    dimension: str  # total, actor, tema o municipio
    clave: str
    semana: date
    notas: int  # independientes de la semana
    previos: tuple[int, ...]  # independientes, de la semana más antigua a la más cercana
    promedio: Decimal


@dataclass(frozen=True)
class MedioConteo:
    medio: str
    medio_propio: bool
    notas: int


@dataclass(frozen=True)
class Cruce:
    tema: str
    cvegeo: str
    notas: int
    medio_propio: int


@dataclass(frozen=True)
class ResumenSemana:
    semana: date
    fin: date
    notas: int
    medio_propio: int
    tema: str | None  # el tema con más notas en la semana (empate: por clave)
    tema_notas: int


@dataclass(frozen=True)
class Volumen:
    semanas: tuple[date, ...]  # lunes, en orden; la última es la semana en curso
    en_curso: date
    desde: date
    hasta: date
    cobertura_desde: date | None  # primera semana con el mínimo de notas; None = aún no hay
    total: Serie
    por_actor: tuple[Serie, ...]
    por_tema: tuple[Serie, ...]
    por_municipio: tuple[Serie, ...]
    medios: tuple[MedioConteo, ...]
    picos: tuple[Pico, ...]
    tema_municipio: tuple[Cruce, ...]
    ultima_cerrada: ResumenSemana
    notas_en_curso: int


def semana(fecha: date) -> date:
    """Lunes de la semana (lunes a domingo) de una fecha."""
    return fecha - timedelta(days=fecha.weekday())


def _unicas(notas: Iterable[Nota]) -> list[Nota]:
    """Una nota cuenta una vez aunque llegue repetida (la primera gana)."""
    vistas: dict[str, Nota] = {}
    for n in notas:
        vistas.setdefault(n.doc_id, n)
    return list(vistas.values())


def _cobertura(notas: list[Nota], minimo: int) -> date | None:
    por_semana = Counter(semana(n.fecha) for n in notas)
    con_minimo = [s for s, k in por_semana.items() if k >= minimo]
    return min(con_minimo) if con_minimo else None


def _series(
    dimension: str,
    notas: list[Nota],
    llaves: Callable[[Nota], Iterable[Hashable]],
    semanas: tuple[date, ...],
    en_curso: date,
    cobertura: date | None,
    regla: ReglaPico,
) -> tuple[list[Serie], list[Pico]]:
    cuentas: dict[str, dict[date, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for n in notas:
        for llave in set(llaves(n)):
            par = cuentas[str(llave)][semana(n.fecha)]
            par[0] += 1
            par[1] += n.medio_propio
    series: list[Serie] = []
    picos: list[Pico] = []
    for clave, por_semana in cuentas.items():
        propias_con_minimo = [s for s, (todas, _) in por_semana.items() if todas >= regla.minimo]
        inicio = min(propias_con_minimo) if propias_con_minimo else None

        def independientes(s: date, por_semana: dict[date, list[int]] = por_semana) -> int:
            todas, propias = por_semana.get(s, (0, 0))
            return todas - propias

        celdas = []
        for s in semanas:
            todas, propias = por_semana.get(s, (0, 0))
            previos = tuple(
                independientes(s - timedelta(weeks=k)) for k in range(regla.semanas_previas, 0, -1)
            )
            promedio = Decimal(sum(previos)) / len(previos)
            actual = todas - propias
            es_pico = (
                dimension != "total"
                and s != en_curso
                and cobertura is not None
                and inicio is not None
                and s - timedelta(weeks=regla.semanas_previas) >= inicio
                and s - timedelta(weeks=regla.semanas_previas) >= cobertura
                and actual >= regla.minimo
                and Decimal(actual) >= regla.umbral * promedio
            )
            if es_pico:
                picos.append(Pico(dimension, clave, s, actual, previos, promedio))
            celdas.append(Celda(todas, propias, es_pico))
        if any(c.notas for c in celdas):
            series.append(
                Serie(clave, sum(c.notas for c in celdas), sum(c.medio_propio for c in celdas), tuple(celdas))
            )
    series.sort(key=lambda x: (-x.notas, x.clave))
    return series, picos


def calcular(
    notas: Iterable[Nota], hoy: date, semanas: int = SEMANAS_POR_OMISION, regla: ReglaPico = REGLA
) -> Volumen:
    """Volumen de las últimas `semanas` semanas (la última es la que está en curso en `hoy`).

    Recibe todas las notas (no solo las del periodo): los picos de las primeras semanas mostradas se comparan
    contra semanas anteriores a la ventana."""
    if not SEMANAS_MINIMO <= semanas <= SEMANAS_MAXIMO:
        raise ValueError(f"Las semanas deben estar entre {SEMANAS_MINIMO} y {SEMANAS_MAXIMO}")
    lista = _unicas(notas)
    en_curso = semana(hoy)
    lunes = tuple(en_curso - timedelta(weeks=k) for k in range(semanas - 1, -1, -1))
    desde, hasta = lunes[0], en_curso + timedelta(days=6)
    cobertura = _cobertura(lista, regla.minimo)

    def series(
        dimension: str, llaves: Callable[[Nota], Iterable[Hashable]]
    ) -> tuple[list[Serie], list[Pico]]:
        return _series(dimension, lista, llaves, lunes, en_curso, cobertura, regla)

    totales, picos_total = series("total", lambda n: ["total"])
    actores, picos_actor = series("actor", lambda n: n.actores)
    temas, picos_tema = series("tema", lambda n: {t for t, _ in n.temas_municipios})
    municipios, picos_municipio = series("municipio", lambda n: {m for _, m in n.temas_municipios})
    vacia = Serie("total", 0, 0, tuple(Celda(0, 0) for _ in lunes))
    total = totales[0] if totales else vacia

    en_ventana = [n for n in lista if desde <= n.fecha <= hasta]
    por_medio: Counter[tuple[str, bool]] = Counter((n.medio, n.medio_propio) for n in en_ventana)
    medios = sorted(
        (MedioConteo(m, propio, k) for (m, propio), k in por_medio.items()), key=lambda x: (-x.notas, x.medio)
    )
    cruces: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for n in en_ventana:
        for par in n.temas_municipios:
            cruces[par][0] += 1
            cruces[par][1] += n.medio_propio
    tema_municipio = sorted(
        (Cruce(t, m, k, p) for (t, m), (k, p) in cruces.items()),
        key=lambda x: (-x.notas, x.tema, x.cvegeo),
    )

    cerrada = en_curso - timedelta(weeks=1)
    de_cerrada = [n for n in lista if semana(n.fecha) == cerrada]
    por_tema = Counter(t for n in de_cerrada for t in {t for t, _ in n.temas_municipios})
    mayor = min(por_tema.items(), key=lambda x: (-x[1], x[0])) if por_tema else None
    resumen = ResumenSemana(
        semana=cerrada,
        fin=cerrada + timedelta(days=6),
        notas=len(de_cerrada),
        medio_propio=sum(n.medio_propio for n in de_cerrada),
        tema=mayor[0] if mayor else None,
        tema_notas=mayor[1] if mayor else 0,
    )
    picos = sorted(
        [*picos_total, *picos_actor, *picos_tema, *picos_municipio],
        key=lambda p: (-p.semana.toordinal(), -p.notas, p.dimension, p.clave),
    )
    return Volumen(
        semanas=lunes,
        en_curso=en_curso,
        desde=desde,
        hasta=hasta,
        cobertura_desde=cobertura,
        total=total,
        por_actor=tuple(actores),
        por_tema=tuple(temas),
        por_municipio=tuple(municipios),
        medios=tuple(medios),
        picos=tuple(picos),
        tema_municipio=tuple(tema_municipio),
        ultima_cerrada=resumen,
        notas_en_curso=total.semanas[-1].notas,
    )
