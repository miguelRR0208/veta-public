"""Encuestas publicadas por terceros (E8; RF-M3-07 a 09, HU-16): ficha, saldo, series y candidato contra
partido.

VETA no hace encuestas propias (R10): registra las publicadas y las analiza.

**Decisión del usuario (9 nov 2026): VETA no clasifica la confiabilidad.** La ficha muestra los hechos (quién
la hizo y la pagó, cuándo, cómo, a cuántas personas, margen, registro ante la autoridad, metodología, si el
medio coincide con la fuente primaria y si salió en un medio propio) y el lector juzga. Lo que falta no se
inventa: la ficha lo dice con un aviso (`AVISOS`).

- **Saldo** = opinión buena − opinión mala de la misma encuesta, escenario y actor. El `saldo_publicado`
  solo se usa cuando la casa no publicó el desglose (RF-M3-07; contrato, tabla 5).
- **Series:** la clave es (grupo, escenario, métrica, actor); los escenarios nunca se mezclan y la preferencia
  por partido (grupo `partido`) va aparte de la del candidato (grupo `candidato`). El grupo de cada métrica
  sale del catálogo `oro.metrica_serie`; las métricas del grupo `otra` se ven en la ficha, no en la tendencia.
- **Margen:** la banda es valor ± margen publicado (de 0 a 100). Sin margen publicado no hay banda. El
  saldo no lleva banda: su error no es el margen de una proporción y no se estima (R11).
- **Fecha:** la del fin del levantamiento; si la casa no la publicó, la de publicación de la nota, con aviso.
- **Candidato contra partido** (sesión 9): contra quien lo postula según la encuesta (coalición o partido) o,
  si la encuesta no lo dice, contra su partido; solo la intención bruta y solo cuenta por encima del margen.
"""

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

BUENA, MALA, SALDO_PUBLICADO = "opinion_buena", "opinion_mala", "saldo_publicado"
SALDO = "saldo"  # métrica derivada de la serie (no es de D-16: no se captura, se calcula)
GRUPOS_EN_TENDENCIA = ("candidato", "partido", "opinion")
CIEN = Decimal(100)
# Candidato contra partido: solo la intención bruta, que tiene la misma base que la preferencia por
# partido (todos los entrevistados). La efectiva quita a los indecisos de un solo lado y agrandaría la
# diferencia (R11). Decisión del usuario del 10 nov 2026.
METRICA_CONTRA_PARTIDO = "intencion_bruta"
# Contra quién se compara (sesión 9 de E8, decisión del usuario del 10 nov 2026): si la encuesta plantea quién
# postula al candidato en el escenario (partido o coalición), contra eso; si no, contra su partido.
CONTRA_POSTULACION, CONTRA_PARTIDO = "postulacion", "partido"
MOTIVOS_NO_COMPARABLE: dict[str, str] = {
    "sin_preferencias": "La encuesta no publica preferencia por partido",
    "sin_preferencia_publicada": "La encuesta no publica la preferencia por ese partido o coalición",
    "sin_partido": "No se sabe quién lo postula ni a qué partido pertenece",
}

AVISOS: dict[str, str] = {
    "sin_margen": "Sin margen de error publicado",
    "fecha_de_publicacion": (
        "La casa no publicó las fechas de levantamiento: se ubica por la fecha de publicación de la nota"
    ),
    "sin_fecha": "Sin fechas de levantamiento ni de publicación",
    "sin_muestra": "Sin tamaño de muestra publicado",
    "sin_metodo": "Sin método de levantamiento publicado",
    "metodologia_no_publica": "No publica su metodología completa",
    "registro_por_verificar": "Registro ante la autoridad electoral por verificar",
    "sin_registro": "No está registrada ante la autoridad electoral",
    "coincidencia_por_verificar": "Por verificar si el medio coincide con la fuente primaria",
    "no_coincide_con_fuente": "Lo que publicó el medio no coincide con la fuente primaria",
    "medio_propio": "Difundida por un medio propio del aspirante: no es independiente (R8)",
}


@dataclass(frozen=True)
class FichaEncuesta:
    clave: str
    casa: str
    cliente: str | None
    levantamiento_inicio: date | None
    levantamiento_fin: date | None
    fecha_publicacion: date | None  # la de la nota que la difundió
    muestra: int | None
    metodo: str | None
    margen_error: Decimal | None
    registrada_ante: str  # D-17: ieez, ine, no, por_verificar
    metodologia_publica: bool
    coincide_medio: str  # D-78: si, no, por_verificar, sin_medio
    medio_propio: bool


@dataclass(frozen=True)
class Resultado:
    encuesta: str
    escenario: str
    actor: str
    metrica: str
    valor: Decimal
    pagina: int | None = None  # página del estudio (IC-05)
    nota: str = ""


@dataclass(frozen=True)
class Saldo:
    encuesta: str
    escenario: str
    actor: str
    valor: Decimal
    origen: str  # calculado o publicado


@dataclass(frozen=True)
class Punto:
    encuesta: str
    grupo: str
    escenario: str
    metrica: str
    actor: str
    valor: Decimal
    origen: str  # publicado (lo dio la casa) o calculado (saldo)
    fecha: date | None
    tipo_fecha: str  # levantamiento, publicacion o sin_fecha
    margen: Decimal | None
    inferior: Decimal | None
    superior: Decimal | None


@dataclass(frozen=True)
class Diferencia:
    encuesta: str
    escenario: str
    candidato: str
    metrica: str
    valor_candidato: Decimal
    partido: str  # el partido o la coalición contra la que se compara
    escenario_partido: str
    valor_partido: Decimal
    diferencia: Decimal  # candidato − partido, en puntos
    contra: str = CONTRA_PARTIDO  # postulacion (la encuesta dice quién lo postula) o partido (su militancia)
    margen: Decimal | None = None  # el publicado por la casa
    supera_margen: bool | None = None  # None: sin margen publicado (no cuenta)


@dataclass(frozen=True)
class NoComparable:
    """Lo que no se compara y por qué (`MOTIVOS_NO_COMPARABLE`). Sin escenario ni candidato, la encuesta
    entera (no publica preferencia por partido)."""

    encuesta: str
    escenario: str
    candidato: str
    partido: str  # contra quién tocaba compararlo ("" si no hay a quién)
    contra: str
    motivo: str


@dataclass(frozen=True)
class CandidatoContraPartido:
    diferencias: tuple[Diferencia, ...]
    no_comparables: tuple[NoComparable, ...]


def avisos(f: FichaEncuesta) -> tuple[str, ...]:
    """Claves de `AVISOS` que aplican a la ficha, en orden fijo. Son hechos, no una calificación."""
    a: list[str] = []
    if f.margen_error is None:
        a.append("sin_margen")
    if f.levantamiento_inicio is None and f.levantamiento_fin is None:
        a.append("fecha_de_publicacion" if f.fecha_publicacion is not None else "sin_fecha")
    if f.muestra is None:
        a.append("sin_muestra")
    if f.metodo is None:
        a.append("sin_metodo")
    if not f.metodologia_publica:
        a.append("metodologia_no_publica")
    if f.registrada_ante == "por_verificar":
        a.append("registro_por_verificar")
    elif f.registrada_ante == "no":
        a.append("sin_registro")
    if f.coincide_medio == "por_verificar":
        a.append("coincidencia_por_verificar")
    elif f.coincide_medio == "no":
        a.append("no_coincide_con_fuente")
    if f.medio_propio:
        a.append("medio_propio")
    return tuple(a)


def fecha_de_serie(f: FichaEncuesta) -> tuple[date | None, str]:
    levantamiento = f.levantamiento_fin or f.levantamiento_inicio
    if levantamiento is not None:
        return levantamiento, "levantamiento"
    if f.fecha_publicacion is not None:
        return f.fecha_publicacion, "publicacion"
    return None, "sin_fecha"


def _indice(resultados: Iterable[Resultado]) -> dict[tuple[str, str, str], dict[str, Decimal]]:
    grupos: dict[tuple[str, str, str], dict[str, Decimal]] = defaultdict(dict)
    for r in resultados:
        metricas = grupos[(r.encuesta, r.escenario, r.actor)]
        if r.metrica in metricas:
            raise ValueError(
                f"{r.encuesta}: «{r.metrica}» de «{r.actor}» aparece dos veces "
                f"en el escenario «{r.escenario}»"
            )
        metricas[r.metrica] = r.valor
    return grupos


def saldos(resultados: Iterable[Resultado]) -> list[Saldo]:
    """Saldo por encuesta, escenario y actor: calculado si hay buena y mala; si no, el publicado (si lo
    hay)."""
    salida = []
    for (encuesta, escenario, actor), m in sorted(_indice(resultados).items()):
        if BUENA in m and MALA in m:
            salida.append(Saldo(encuesta, escenario, actor, m[BUENA] - m[MALA], "calculado"))
        elif SALDO_PUBLICADO in m:
            salida.append(Saldo(encuesta, escenario, actor, m[SALDO_PUBLICADO], "publicado"))
    return salida


def _banda(valor: Decimal, margen: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
    if margen is None:
        return None, None
    return max(valor - margen, Decimal(0)), min(valor + margen, CIEN)


def puntos(
    resultados: Sequence[Resultado],
    fichas: Mapping[str, FichaEncuesta],
    grupos: Mapping[str, str],
) -> list[Punto]:
    """Puntos de la tendencia (grupos candidato, partido y opinión, más el saldo). `grupos`: métrica → grupo
    (catálogo `oro.metrica_serie`); una métrica sin grupo es `otra` y no entra."""
    salida = []
    for r in resultados:
        grupo = grupos.get(r.metrica, "otra")
        if grupo not in GRUPOS_EN_TENDENCIA or r.metrica == SALDO_PUBLICADO:
            continue
        f = fichas[r.encuesta]
        fecha, tipo = fecha_de_serie(f)
        inferior, superior = _banda(r.valor, f.margen_error)
        salida.append(
            Punto(r.encuesta, grupo, r.escenario, r.metrica, r.actor, r.valor, "publicado", fecha, tipo,
                  f.margen_error, inferior, superior)
        )  # fmt: skip
    for s in saldos(resultados):
        fecha, tipo = fecha_de_serie(fichas[s.encuesta])
        salida.append(
            Punto(s.encuesta, "opinion", s.escenario, SALDO, s.actor, s.valor, s.origen, fecha, tipo,
                  None, None, None)
        )  # fmt: skip
    return salida


def series(pts: Iterable[Punto]) -> dict[tuple[str, str, str, str], list[Punto]]:
    """Una serie por (grupo, escenario, métrica, actor), en orden de fecha. Lo que no tiene fecha no entra
    a la tendencia (se ve en la ficha)."""
    salida: dict[tuple[str, str, str, str], list[Punto]] = defaultdict(list)
    for p in pts:
        if p.fecha is not None:
            salida[(p.grupo, p.escenario, p.metrica, p.actor)].append(p)
    for lista in salida.values():
        lista.sort(key=lambda p: (p.fecha or date.min, p.encuesta))
    return dict(sorted(salida.items()))


def supera(diferencia: Decimal, margen: Decimal | None) -> bool | None:
    """La diferencia cuenta solo si supera el margen publicado; sin margen no hay con qué medirla (None). Es
    una regla prudente y explicable, no una prueba estadística (R11)."""
    return None if margen is None else abs(diferencia) > margen


def candidato_contra_partido(
    resultados: Sequence[Resultado],
    fichas: Mapping[str, FichaEncuesta],
    grupos: Mapping[str, str],
    postulaciones: Mapping[tuple[str, str, str], str],
    militancia_de: Callable[[str, date | None], Sequence[str]],
    contendientes: Collection[str] = (),
) -> CandidatoContraPartido:
    """Candidato contra quien lo postula **en la misma encuesta** (RF-M3-09; sesión 9 de E8).

    - `postulaciones[(encuesta, escenario, candidato)]`: el partido o la coalición con la que la encuesta
      plantea al candidato en ese escenario. Entonces se compara contra eso y nada más: si la casa no publica
      esa preferencia, no se compara (no se suman partidos para armar una coalición).
    - Si la encuesta no dice quién lo postula, contra su partido (`militancia_de(actor, fecha)`, de
      `oro.actor_vinculo`).
    - Solo la intención bruta (`METRICA_CONTRA_PARTIDO`): la efectiva tiene otra base.
    - Una diferencia por escenario; no se promedian escenarios. `supera_margen` dice si cuenta.

    Lo que no se compara sale en `no_comparables` con su motivo; de un actor sin postulación ni partido (una
    opción como «no sabe») solo se informa si está en `contendientes`."""
    preferencias: dict[tuple[str, str], list[Resultado]] = defaultdict(list)
    for r in resultados:
        if grupos.get(r.metrica) == "partido":
            preferencias[(r.encuesta, r.actor)].append(r)
    con_preferencias = {encuesta for encuesta, _ in preferencias}
    diferencias: list[Diferencia] = []
    no_comparables: set[NoComparable] = set()
    for r in resultados:
        if r.metrica != METRICA_CONTRA_PARTIDO or grupos.get(r.metrica) != "candidato":
            continue
        ficha = fichas[r.encuesta]
        postulado = postulaciones.get((r.encuesta, r.escenario, r.actor))
        if postulado:
            objetivos, contra = [postulado], CONTRA_POSTULACION
        else:
            objetivos, contra = list(militancia_de(r.actor, fecha_de_serie(ficha)[0])), CONTRA_PARTIDO
        if not objetivos:
            if r.actor in contendientes:
                no_comparables.add(NoComparable(r.encuesta, r.escenario, r.actor, "", contra, "sin_partido"))
            continue
        if r.encuesta not in con_preferencias:
            no_comparables.add(NoComparable(r.encuesta, "", "", "", "", "sin_preferencias"))
            continue
        for partido in objetivos:
            prefs = preferencias.get((r.encuesta, partido), [])
            if not prefs:
                no_comparables.add(
                    NoComparable(
                        r.encuesta, r.escenario, r.actor, partido, contra, "sin_preferencia_publicada"
                    )
                )
            for p in sorted(prefs, key=lambda p: p.escenario):
                d = r.valor - p.valor
                diferencias.append(
                    Diferencia(r.encuesta, r.escenario, r.actor, r.metrica, r.valor, partido, p.escenario,
                               p.valor, d, contra, ficha.margen_error, supera(d, ficha.margen_error))
                )  # fmt: skip
    return CandidatoContraPartido(
        tuple(sorted(diferencias, key=lambda d: (d.encuesta, d.candidato, d.escenario, d.partido))),
        tuple(sorted(no_comparables, key=lambda n: (n.encuesta, n.candidato, n.escenario, n.partido))),
    )
