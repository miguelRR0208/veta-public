"""Cifras citadas contra el valor oficial comparable (E8; RF-M3-14, HU-15, R11, RT-15).

Una cifra solo se compara con un valor oficial **comparable en periodo, territorio y definición**. Si no lo
es, no se compara y se dice por qué (D-81). Nada se corrige a mano y nada se estima.

- **Periodo** (decisión del usuario del 9 nov 2026): cada cifra guarda inicio y fin, leídos del texto que citó
  el actor: «2024» (todo el año), «2022-2023» (los dos años), «2026 (a oct)» (de enero a fin de octubre) y los
  periodos con nombre del catálogo («administración estatal»; sin fin, llega a la fecha de la cita). Lo que el
  catálogo llama «no declarado» («anual», «actual») toma el último periodo oficial completo y lleva la marca
  `periodo_no_declarado`. Lo que no se puede leer espera a que el operador escriba las fechas.
- **Liga** (catálogo `oro.cifra_indicador`, editable): indicador oficial (o ninguno, con su motivo),
  territorio, cómo se arma el valor oficial (`unico`: un valor con el mismo periodo; `suma`: valores que
  cubren el periodo exacto sin huecos ni traslapes; `diferencia`: valor al cierre menos valor al cierre
  previo al inicio), factor de unidad (cifra × factor = unidad oficial; también el signo, p. ej. «empleos
  perdidos») y tolerancias.
- **Tolerancia:** coincide si el valor oficial cae en [bajo − t, alto + t], con t = máx(relativa × |oficial|,
  absoluta); un rango «a-b» se compara completo.
- **Ruptura (RT-15):** no se suman ni se restan valores de metodologías distintas si alguna abre una ruptura.
"""

import re
import unicodedata
from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

AGREGACIONES = ("unico", "suma", "diferencia")

MESES = {
    "ene": 1, "enero": 1, "feb": 2, "febrero": 2, "mar": 3, "marzo": 3, "abr": 4, "abril": 4, "may": 5,
    "mayo": 5, "jun": 6, "junio": 6, "jul": 7, "julio": 7, "ago": 8, "agosto": 8, "sep": 9, "sept": 9,
    "septiembre": 9, "oct": 10, "octubre": 10, "nov": 11, "noviembre": 11, "dic": 12, "diciembre": 12,
}  # fmt: skip

_ANIO = re.compile(r"^(\d{4})$")
_ANIOS = re.compile(r"^(\d{4})\s*[-–]\s*(\d{4})$")
_ANIO_A_MES = re.compile(r"^(\d{4})\s*\(\s*(?:a|hasta)\s+([a-z]+)\.?\s*\)$")


def normalizar(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return " ".join(sin_acentos.lower().split())


@dataclass(frozen=True)
class Periodo:
    inicio: date
    fin: date

    def __post_init__(self) -> None:
        if self.inicio > self.fin:
            raise ValueError(f"periodo al revés: {self.inicio} > {self.fin}")


@dataclass(frozen=True)
class LecturaPeriodo:
    periodo: Periodo | None
    declarado: bool  # False: el actor no dijo el periodo («anual», «actual» o vacío)
    motivo: str | None = None  # periodo_sin_leer cuando no se pudo leer


@dataclass(frozen=True)
class PeriodoNombrado:
    inicio: date
    fin: date | None  # sin fin: llega a la fecha de la cita


def _anio(a: int) -> Periodo:
    return Periodo(date(a, 1, 1), date(a, 12, 31))


def leer_periodo(
    texto: str | None,
    *,
    fecha_cita: date,
    nombrados: Mapping[str, PeriodoNombrado],
    no_declarados: Iterable[str],
) -> LecturaPeriodo:
    t = normalizar(texto or "")
    no_decl = {normalizar(x) for x in no_declarados}
    if not t or t in no_decl or any(t.startswith(x + " ") for x in no_decl):
        return LecturaPeriodo(None, False)
    if m := _ANIO.match(t):
        return LecturaPeriodo(_anio(int(m[1])), True)
    if m := _ANIOS.match(t):
        a, b = int(m[1]), int(m[2])
        if a <= b:
            return LecturaPeriodo(Periodo(date(a, 1, 1), date(b, 12, 31)), True)
    if (m := _ANIO_A_MES.match(t)) and m[2] in MESES:
        a, mes = int(m[1]), MESES[m[2]]
        return LecturaPeriodo(Periodo(date(a, 1, 1), date(a, mes, monthrange(a, mes)[1])), True)
    for nombre, p in sorted(nombrados.items(), key=lambda kv: -len(kv[0])):
        n = normalizar(nombre)
        if t == n or t.startswith(n + " ") or t.startswith(n + "("):
            fin = p.fin or fecha_cita
            if p.inicio <= fin:
                return LecturaPeriodo(Periodo(p.inicio, fin), True)
    return LecturaPeriodo(None, True, "periodo_sin_leer")


@dataclass(frozen=True)
class Liga:
    indicador_texto: str
    indicador: str | None  # clave de oro.indicador; None = sin fuente oficial (con motivo)
    motivo: str | None = None  # D-81
    territorio: str | None = None  # cvegeo («32» = estado)
    agregacion: str = "unico"
    factor: Decimal = Decimal(1)
    tolerancia_relativa: Decimal = Decimal(0)
    tolerancia_absoluta: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        if self.agregacion not in AGREGACIONES:
            raise ValueError(f"agregación desconocida: «{self.agregacion}»")
        if self.indicador is None and not self.motivo:
            raise ValueError(f"«{self.indicador_texto}»: sin indicador hace falta el motivo")


@dataclass(frozen=True)
class ValorOficial:
    id: int
    periodo: Periodo
    valor: Decimal
    territorio: str
    metodologia: str | None = None
    ruptura: bool = False  # la metodología abre una ruptura de serie


@dataclass(frozen=True)
class CifraACotejar:
    clave: str
    actor: str
    indicador_texto: str
    valor: Decimal
    valor_maximo: Decimal | None
    lectura: LecturaPeriodo
    territorio: str | None = None


@dataclass(frozen=True)
class Cotejo:
    estado: str  # D-14: por_verificar, coincide, difiere, sin_fuente_oficial
    motivo: str | None = None  # D-81
    valor_oficial: Decimal | None = None
    valores: tuple[int, ...] = ()
    periodo: Periodo | None = None
    marcas: tuple[str, ...] = field(default=())
    diferencia_relativa: Decimal | None = None


def _contiguos(valores: Sequence[ValorOficial], periodo: Periodo) -> bool:
    if not valores or valores[0].periodo.inicio != periodo.inicio or valores[-1].periodo.fin != periodo.fin:
        return False
    return all(b.periodo.inicio == a.periodo.fin + timedelta(days=1) for a, b in pairwise(valores))


def _dentro(oficiales: Iterable[ValorOficial], periodo: Periodo) -> list[ValorOficial]:
    return sorted(
        (v for v in oficiales if periodo.inicio <= v.periodo.inicio and v.periodo.fin <= periodo.fin),
        key=lambda v: (v.periodo.inicio, v.periodo.fin),
    )


def _ultimo_periodo(agregacion: str, oficiales: Sequence[ValorOficial]) -> Periodo | None:
    """El último periodo oficial completo: el último valor (`unico`) o el último año calendario cubierto sin
    huecos (`suma`). Una diferencia sin periodo declarado no se infiere."""
    if agregacion == "unico":
        return max((v.periodo for v in oficiales), key=lambda p: (p.fin, p.inicio), default=None)
    if agregacion == "suma":
        for a in sorted({v.periodo.fin.year for v in oficiales}, reverse=True):
            if _contiguos(_dentro(oficiales, _anio(a)), _anio(a)):
                return _anio(a)
    return None


def _seleccion(
    liga: Liga, oficiales: Sequence[ValorOficial], p: Periodo
) -> tuple[Decimal, list[ValorOficial]]:
    if liga.agregacion == "unico":
        iguales = [v for v in oficiales if v.periodo == p]
        if len(iguales) != 1:
            raise LookupError
        return iguales[0].valor, iguales
    if liga.agregacion == "suma":
        dentro = _dentro(oficiales, p)
        if not _contiguos(dentro, p):
            raise LookupError
        return sum((v.valor for v in dentro), Decimal(0)), dentro
    previo = p.inicio - timedelta(days=1)
    cierre = [v for v in oficiales if v.periodo.fin == p.fin]
    antes = [v for v in oficiales if v.periodo.fin == previo]
    if len(cierre) != 1 or len(antes) != 1:
        raise LookupError
    return cierre[0].valor - antes[0].valor, [antes[0], cierre[0]]


def _intervalo(valor: Decimal, maximo: Decimal | None, factor: Decimal) -> tuple[Decimal, Decimal]:
    a, b = valor * factor, (maximo if maximo is not None else valor) * factor
    return min(a, b), max(a, b)


def _tolerancia(liga: Liga, referencia: Decimal) -> Decimal:
    return max(abs(referencia) * liga.tolerancia_relativa, liga.tolerancia_absoluta)


def cotejar(cifra: CifraACotejar, liga: Liga | None, oficiales: Sequence[ValorOficial]) -> Cotejo:
    if liga is None:
        return Cotejo("por_verificar", "sin_liga")
    if liga.indicador is None:
        return Cotejo("sin_fuente_oficial", liga.motivo)
    if cifra.territorio and liga.territorio and cifra.territorio != liga.territorio:
        return Cotejo("sin_fuente_oficial", "territorio_distinto")
    oficiales = [v for v in oficiales if liga.territorio is None or v.territorio == liga.territorio]
    if not oficiales:
        return Cotejo("sin_fuente_oficial", "fuente_no_cargada")
    marcas: tuple[str, ...] = ()
    periodo = cifra.lectura.periodo
    if periodo is None:
        if cifra.lectura.declarado:
            return Cotejo("por_verificar", cifra.lectura.motivo or "periodo_sin_leer")
        periodo = _ultimo_periodo(liga.agregacion, oficiales)
        if periodo is None:
            return Cotejo("por_verificar", "periodo_sin_leer")
        marcas = ("periodo_no_declarado",)
    try:
        oficial, usados = _seleccion(liga, oficiales, periodo)
    except LookupError:
        return Cotejo("sin_fuente_oficial", "periodo_distinto", periodo=periodo, marcas=marcas)
    if len({v.metodologia for v in usados}) > 1 and any(v.ruptura for v in usados):
        return Cotejo("sin_fuente_oficial", "ruptura_serie", periodo=periodo, marcas=marcas)
    bajo, alto = _intervalo(cifra.valor, cifra.valor_maximo, liga.factor)
    t = _tolerancia(liga, oficial)
    estado = "coincide" if bajo - t <= oficial <= alto + t else "difiere"
    diferencia = None
    if oficial != 0:
        diferencia = (((bajo + alto) / 2 - oficial) / abs(oficial)).quantize(Decimal("0.0001"))
    return Cotejo(estado, None, oficial, tuple(v.id for v in usados), periodo, marcas, diferencia)


def inconsistencias_propias(
    cifras: Iterable[CifraACotejar], ligas: Mapping[str, Liga]
) -> list[tuple[str, ...]]:
    """Grupos de cifras del mismo actor, sobre el mismo dato y el mismo periodo declarado, que no cuadran
    entre sí (algún par de intervalos no se toca ni con la tolerancia de la liga; sin liga, sin
    tolerancia). Las que no tienen periodo declarado no se comparan entre sí: podrían hablar de años
    distintos (R11)."""
    grupos: dict[tuple[str, str, Periodo], list[CifraACotejar]] = defaultdict(list)
    for c in cifras:
        if c.lectura.declarado and c.lectura.periodo is not None:
            grupos[(c.actor, c.indicador_texto, c.lectura.periodo)].append(c)
    salida = []
    for (_, indicador, _), lista in sorted(
        grupos.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2].inicio)
    ):
        if len(lista) < 2:
            continue
        liga = ligas.get(indicador)
        intervalos = [_intervalo(c.valor, c.valor_maximo, Decimal(1)) for c in lista]
        referencia = max(abs(v) for par in intervalos for v in par)
        t = _tolerancia(liga, referencia) if liga else Decimal(0)
        if any(
            a[1] + t < b[0] or b[1] + t < a[0] for i, a in enumerate(intervalos) for b in intervalos[i + 1 :]
        ):
            salida.append(tuple(sorted(c.clave for c in lista)))
    return salida


def leer_ligas(filas: Iterable[Mapping[str, str]]) -> dict[str, Liga]:
    """Ligas desde las filas de `catalogos/discurso/cifras_indicadores.csv` (o del panel)."""
    salida: dict[str, Liga] = {}
    for f in filas:
        texto = (f.get("indicador_texto") or "").strip()
        if texto in salida:
            raise ValueError(f"liga repetida: «{texto}»")
        salida[texto] = Liga(
            texto,
            (f.get("indicador") or "").strip() or None,
            (f.get("motivo") or "").strip() or None,
            (f.get("territorio") or "").strip() or None,
            (f.get("agregacion") or "").strip() or "unico",
            Decimal((f.get("factor") or "").strip() or "1"),
            Decimal((f.get("tolerancia_relativa") or "").strip() or "0"),
            Decimal((f.get("tolerancia_absoluta") or "").strip() or "0"),
        )
    return salida


# Estados a los que VETA llega con datos (oficiales o del propio actor): siempre se escriben.
CONCLUYENTES = frozenset({"coincide", "difiere", "inconsistente_consigo_mismo"})


@dataclass(frozen=True)
class EstadoResuelto:
    estado: str
    calculado: bool  # True: estado_origen = calculado; False: se conserva el juicio del paquete
    estado_calculado: str  # lo que VETA concluyó, aunque no se escriba (queda en el rastro)


def resolver_estado(estado_paquete: str, cotejo: Cotejo, inconsistente: bool) -> EstadoResuelto:
    """Estado final de una cifra (decisión del 9 nov, sesión 2). El cotejo contra lo oficial manda; si no
    concluye y la cifra no cuadra con otras del mismo actor, queda `inconsistente_consigo_mismo`. Si VETA solo
    llega a «sin fuente oficial» o «por verificar» y el paquete trae un juicio del analista (coincide, difiere
    o inconsistente), se conserva ese juicio: nada se pierde hasta que lo revise una persona."""
    calculado = cotejo.estado
    if inconsistente and calculado not in {"coincide", "difiere"}:
        calculado = "inconsistente_consigo_mismo"
    if calculado not in CONCLUYENTES and estado_paquete in CONCLUYENTES:
        return EstadoResuelto(estado_paquete, False, calculado)
    return EstadoResuelto(calculado, True, calculado)
