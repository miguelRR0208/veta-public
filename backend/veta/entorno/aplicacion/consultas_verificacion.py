"""Consultas de encuestas, tendencia, trayectoria y consistencia (E8, sesión 2; UI-08 y UI-09).

Todo se calcula con el dominio a partir de lo guardado: la ficha con sus avisos (no se califica la
confiabilidad, decisión del 9 nov), la tendencia por escenario sin mezclar escenarios con su banda de margen,
el candidato contra quien lo postula en la misma encuesta (sesión 9), la trayectoria con su lista de votos
y las cifras citadas con su cotejo y la fuente oficial (por la capa de aplicación de territorial). Nada aquí
escribe.
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from veta.entorno.dominio import encuestas as e
from veta.entorno.dominio import temas_trayectoria as tt
from veta.entorno.puertos.consultas_verificacion import (
    CifraLeida,
    EncuestaLeida,
    LectorVerificacion,
    RegistroLeido,
)
from veta.territorial.aplicacion.valores_oficiales import ValorPublicado

_lector: LectorVerificacion | None = None


def configurar(lector: LectorVerificacion | None) -> None:
    """Lo conecta `EntornoConfig.ready()` para los demás módulos (hallazgos, ADR-039)."""
    global _lector
    _lector = lector


class ActorDesconocido(LookupError):
    pass


@dataclass(frozen=True)
class FichaConAvisos:
    encuesta: EncuestaLeida
    avisos: tuple[str, ...]
    fecha_serie: date | None
    tipo_fecha: str
    fuera_de_tendencia: tuple[e.Resultado, ...]  # métricas del grupo «otra»: solo en la ficha
    resultados: tuple[e.Resultado, ...] = ()  # todos, para la tarjeta y para corregir lo capturado
    postulaciones: dict[tuple[str, str], str] | None = None  # (escenario, candidato) → partido o coalición


@dataclass(frozen=True)
class Serie:
    grupo: str
    escenario: str
    escenario_nombre: str
    metrica: str
    actor: str
    actor_nombre: str
    puntos: tuple[e.Punto, ...]


@dataclass(frozen=True)
class Tendencia:
    series: tuple[Serie, ...]
    diferencias: tuple[e.Diferencia, ...]
    sin_fecha: tuple[str, ...]  # encuestas que no entran a la tendencia
    casas: dict[str, str] | None = None  # encuesta → casa: la línea une solo puntos de la misma casa
    no_comparables: tuple[e.NoComparable, ...] = ()  # candidato contra partido que no se pudo comparar


@dataclass(frozen=True)
class Trayectoria:
    actor: str
    nombre: str
    registros: tuple[RegistroLeido, ...]
    por_tipo: dict[str, int]
    por_autoria: dict[str, int]
    por_tema: dict[str, int]
    tema_palabras: dict[str, str] | None = None  # registro → tema asignado por palabras (o sin_tema)
    por_tema_palabras: dict[str, int] | None = None
    nombres_temas: dict[str, str] | None = None
    # Contrato 1.4: registro → tema asignado (el de la fuente si lo hay; si no, por palabras), con su origen.
    tema_asignado: dict[str, tt.TemaAsignado] | None = None


@dataclass(frozen=True)
class CifraConFuente:
    cifra: CifraLeida
    valores: tuple[ValorPublicado, ...]


@dataclass(frozen=True)
class Consistencia:
    actor: str
    nombre: str
    cifras: tuple[CifraConFuente, ...]
    por_estado: dict[str, int]


def fichas(lector: LectorVerificacion) -> list[FichaConAvisos]:
    grupos = lector.grupos_metrica()
    otras: dict[str, list[e.Resultado]] = {}
    todos: dict[str, list[e.Resultado]] = {}
    for r in lector.resultados():
        todos.setdefault(r.encuesta, []).append(r)
        if grupos.get(r.metrica, "otra") not in e.GRUPOS_EN_TENDENCIA and r.metrica != e.SALDO_PUBLICADO:
            otras.setdefault(r.encuesta, []).append(r)
    postulaciones: dict[str, dict[tuple[str, str], str]] = {}
    for (encuesta, escenario, actor), partido in lector.postulaciones().items():
        postulaciones.setdefault(encuesta, {})[(escenario, actor)] = partido
    salida = []
    for x in lector.encuestas():
        fecha, tipo = e.fecha_de_serie(x.ficha)
        clave = x.ficha.clave
        salida.append(
            FichaConAvisos(
                x,
                e.avisos(x.ficha),
                fecha,
                tipo,
                tuple(otras.get(clave, [])),
                tuple(todos.get(clave, [])),
                postulaciones.get(clave, {}),
            )
        )
    return salida


def encuestas_publicadas(desde: date, hasta: date) -> list[FichaConAvisos]:
    """Encuestas difundidas en el periodo, por la fecha de la nota que las publicó (reporte semanal, E9)."""
    if _lector is None:
        raise RuntimeError("Consultas de verificación sin configurar: EntornoConfig.ready() debe conectarlas")
    return sorted(
        (
            f
            for f in fichas(_lector)
            if f.encuesta.ficha.fecha_publicacion is not None
            and desde <= f.encuesta.ficha.fecha_publicacion <= hasta
        ),
        key=lambda f: (f.encuesta.ficha.fecha_publicacion, f.encuesta.ficha.clave),
    )


def _comparar(
    lector: LectorVerificacion,
    resultados: Sequence[e.Resultado],
    fichas: dict[str, e.FichaEncuesta],
    militancia_de: Callable[[str, date | None], Sequence[str]],
) -> e.CandidatoContraPartido:
    return e.candidato_contra_partido(
        resultados,
        fichas,
        lector.grupos_metrica(),
        lector.postulaciones(),
        militancia_de,
        lector.contendientes(),
    )


def tendencia(
    lector: LectorVerificacion,
    militancia_de: Callable[[str, date | None], Sequence[str]],
    grupo: str | None = None,
) -> Tendencia:
    leidas = {x.ficha.clave: x.ficha for x in lector.encuestas()}
    resultados = [r for r in lector.resultados() if r.encuesta in leidas]
    grupos = lector.grupos_metrica()
    escenarios = lector.escenarios()
    nombres = lector.nombres_actores()
    series = [
        Serie(g, esc, escenarios.get(esc, esc), met, act, nombres.get(act, act), tuple(pts))
        for (g, esc, met, act), pts in e.series(e.puntos(resultados, leidas, grupos)).items()
        if grupo is None or g == grupo
    ]
    comparacion = _comparar(lector, resultados, leidas, militancia_de)
    sin_fecha = tuple(sorted(k for k, f in leidas.items() if e.fecha_de_serie(f)[0] is None))
    casas = {k: f.casa for k, f in leidas.items()}
    return Tendencia(tuple(series), comparacion.diferencias, sin_fecha, casas, comparacion.no_comparables)


def _actor(lector: LectorVerificacion, clave: str) -> str:
    leido = lector.actor(clave)
    if leido is None:
        raise ActorDesconocido(clave)
    return leido[0]


def trayectoria(
    lector: LectorVerificacion,
    actor: str,
    reglas_tema: Sequence[tt.ReglaTema] = (),
    equivalencias: Mapping[str, str] | None = None,
) -> Trayectoria:
    """La trayectoria con su lista de votos. Cada registro lleva el tema de su fuente oficial si lo trae
    (contrato 1.4, traducido al catálogo con `equivalencias`) y, si no, el que le dan las palabras de su
    título con `reglas_tema` (semilla editable; lo que no coincide queda «sin tema»)."""
    nombre = _actor(lector, actor)
    registros = tuple(lector.trayectoria(actor))
    por_palabras = {r.registro_id: tt.tema_de(r.descripcion, reglas_tema) or tt.SIN_TEMA for r in registros}
    temas = Counter(t for r in registros for t in (r.temas or ("sin_tema",)))
    nombres = lector.nombres_temas()
    asignado = {
        r.registro_id: tt.asignar(r.temas_fuente, r.descripcion, reglas_tema, equivalencias or {}, nombres)
        for r in registros
    }
    return Trayectoria(
        actor,
        nombre,
        registros,
        dict(sorted(Counter(r.tipo for r in registros).items())),
        dict(sorted(Counter(r.autoria or "sin_autoria" for r in registros).items())),
        dict(sorted(temas.items())),
        por_palabras,
        dict(sorted(Counter(por_palabras.values()).items())),
        nombres,
        asignado,
    )


def consistencia(
    lector: LectorVerificacion,
    actor: str,
    valores_por_id: Callable[[Sequence[int]], Sequence[ValorPublicado]],
) -> Consistencia:
    nombre = _actor(lector, actor)
    cifras = lector.cifras(actor)
    ids = sorted({i for c in cifras for i in c.cotejo.get("valores", [])})
    por_id = {v.id: v for v in valores_por_id(ids)} if ids else {}
    con_fuente = tuple(
        CifraConFuente(c, tuple(por_id[i] for i in c.cotejo.get("valores", []) if i in por_id))
        for c in cifras
    )
    return Consistencia(actor, nombre, con_fuente, dict(sorted(Counter(c.estado for c in cifras).items())))


@dataclass(frozen=True)
class DiferenciaConFicha:
    """Candidato contra quien lo postula en la misma encuesta, con lo que el hallazgo necesita de la
    ficha."""

    encuesta_id: int
    diferencia: e.Diferencia
    casa: str
    fecha: date | None
    tipo_fecha: str
    margen: Decimal | None
    medio_propio: bool
    escenario_nombre: str = ""  # el nombre legible del escenario (para la oración)


@dataclass(frozen=True)
class IntencionPublicada:
    """Un valor de intención de voto por candidato con lo que los hallazgos necesitan de su ficha (9 dic 2026:
    casas que no coinciden y tendencia en la misma casa). Solo puntos con fecha (los de la tendencia)."""

    encuesta_id: int
    encuesta: str
    casa: str
    fecha: date
    margen: Decimal | None
    medio_propio: bool
    escenario: str
    escenario_nombre: str
    metrica: str
    actor: str  # clave
    actor_nombre: str
    contendiente: bool
    valor: Decimal


def intenciones_para_hallazgos() -> list[IntencionPublicada]:
    if _lector is None:
        raise RuntimeError("Consultas de verificación sin configurar: EntornoConfig.ready() debe conectarlas")
    leidas = {x.ficha.clave: x for x in _lector.encuestas()}
    fichas = {k: x.ficha for k, x in leidas.items()}
    resultados = [r for r in _lector.resultados() if r.encuesta in fichas]
    escenarios = _lector.escenarios()
    nombres = _lector.nombres_actores()
    contendientes = _lector.contendientes()
    salida = []
    for p in e.puntos(resultados, fichas, _lector.grupos_metrica()):
        if p.grupo != "candidato" or p.fecha is None:
            continue
        x = leidas[p.encuesta]
        salida.append(
            IntencionPublicada(
                x.id, p.encuesta, x.ficha.casa, p.fecha, x.ficha.margen_error, x.ficha.medio_propio,
                p.escenario, escenarios.get(p.escenario, p.escenario), p.metrica, p.actor,
                nombres.get(p.actor, p.actor),
                p.actor in contendientes, p.valor,
            )
        )  # fmt: skip
    return salida


def diferencias_con_ficha(
    militancia_de: Callable[[str, date | None], Sequence[str]],
) -> list[DiferenciaConFicha]:
    if _lector is None:
        raise RuntimeError("Consultas de verificación sin configurar: EntornoConfig.ready() debe conectarlas")
    leidas = {x.ficha.clave: x for x in _lector.encuestas()}
    fichas = {k: x.ficha for k, x in leidas.items()}
    resultados = [r for r in _lector.resultados() if r.encuesta in fichas]
    escenarios = _lector.escenarios()
    salida = []
    for d in _comparar(_lector, resultados, fichas, militancia_de).diferencias:
        x = leidas[d.encuesta]
        fecha, tipo = e.fecha_de_serie(x.ficha)
        salida.append(
            DiferenciaConFicha(
                x.id,
                d,
                x.ficha.casa,
                fecha,
                tipo,
                x.ficha.margen_error,
                x.ficha.medio_propio,
                escenarios.get(d.escenario, d.escenario),
            )
        )
    return salida
