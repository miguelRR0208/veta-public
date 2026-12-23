"""Consultas de la conversación del Módulo 3 (E9, sesión 2; RF-M3-01, 02, 03, 05, 10, 11, 13).

Menciones, narrativas, alertas, señales de posible actividad coordinada, temas por actor, propuestas, ficha de
rival y actividad. Todo describe a **quien publica**, nunca a la población: no es encuesta ni medición de
opinión (R10). Cada respuesta lleva su base (documentos, afirmaciones y periodo), los absolutos y el medio
propio aparte (R8, R11). Se calcula con el dominio sobre lo que hay en la base en cada momento (captura de
VETA y paquetes; decisión del 11 nov). Nada aquí escribe.
"""

from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from veta.entorno.dominio import alertas as al
from veta.entorno.dominio import conversacion as c
from veta.entorno.dominio.depuracion import TextoComparable, grupos_de_boletin
from veta.entorno.puertos.conversacion import (
    AnuncioLeido,
    CatalogoConversacion,
    DetalleMencion,
    FuenteVisitas,
    LectorConversacion,
    PercepcionLeida,
    PropuestaLeida,
    VisitasDeActor,
)
from veta.plataforma.aplicacion import catalogo_actores, configuracion
from veta.plataforma.aplicacion.configuracion import Parametros

AVISO_R10 = (
    "Señales de quien publica (actores y medios), no medición de opinión ni encuesta. Los conteos "
    "dependen de lo recolectado y capturado; el medio propio se cuenta aparte."
)

_lector: LectorConversacion | None = None
_visitas: FuenteVisitas | None = None


def configurar(lector: LectorConversacion | None) -> None:
    """Lo conecta `EntornoConfig.ready()`."""
    global _lector
    _lector = lector


def configurar_visitas(fuente: FuenteVisitas | None) -> None:
    """Lo conecta `config/conexiones.py` con la lectura de gira (gira y entorno no se importan entre sí)."""
    global _visitas
    _visitas = fuente


def _actual(lector: LectorConversacion | None) -> LectorConversacion:
    if lector is not None:
        return lector
    if _lector is None:
        raise RuntimeError("Conversación sin configurar: EntornoConfig.ready() debe llamar a configurar()")
    return _lector


def _fuente_visitas(fuente: FuenteVisitas | None) -> FuenteVisitas:
    if fuente is not None:
        return fuente
    if _visitas is None:
        raise RuntimeError("Visitas sin conectar: config/conexiones.py debe llamar a configurar_visitas()")
    return _visitas


class PeriodoNoValido(ValueError):
    pass


class ActorDesconocido(LookupError):
    pass


@dataclass(frozen=True)
class Periodo:
    desde: date
    hasta: date


def periodo(desde: date | None, hasta: date | None, *, hoy: date, dias: int) -> Periodo:
    """El periodo pedido; sin fechas, los últimos `dias` días hasta hoy (ventana del discurso)."""
    fin = hasta or hoy
    inicio = desde or fin - timedelta(days=dias)
    if inicio > fin:
        raise PeriodoNoValido("El periodo termina antes de empezar")
    return Periodo(inicio, fin)


def periodo_completo(hasta: date, *, lector: LectorConversacion | None = None) -> Periodo:
    """«Todo» (UI-08): desde la primera afirmación vigente hasta `hasta`; sin datos, solo ese día."""
    fechas = [m.fecha for m in _actual(lector).menciones(None, hasta)]
    return Periodo(min(fechas, default=hasta), hasta)


@dataclass(frozen=True)
class Contexto:
    """Lo que las consultas necesitan de la campaña: quién es el candidato, quiénes los rivales y sus
    parámetros (UI-02)."""

    candidato: str | None
    rivales: tuple[str, ...]
    nombres: dict[str, str]  # todo el catálogo de actores (también partidos y referentes)
    parametros: Parametros
    campana_id: int | None = None

    @property
    def contendientes(self) -> tuple[str, ...]:
        return ((self.candidato,) if self.candidato else ()) + self.rivales


def contexto(campana_id: int) -> Contexto:
    """Contexto de la campaña leído por la capa de aplicación de plataforma (ADR-039)."""
    campana = configuracion.campana(campana_id)
    catalogo = catalogo_actores.catalogo()
    por_id = {a.id: a.clave for a in catalogo.values()}
    candidato = por_id.get(campana.candidato_actor_id) if campana and campana.candidato_actor_id else None
    rivales = tuple(por_id[i] for i in (campana.rivales if campana else ()) if i in por_id)
    return Contexto(
        candidato=candidato,
        rivales=tuple(r for r in rivales if r != candidato),
        nombres={a.clave: a.nombre for a in catalogo.values()},
        parametros=configuracion.vigentes(campana_id).parametros,
        campana_id=campana_id,
    )


def _conocido(ctx: Contexto, actor: str) -> None:
    if actor not in ctx.nombres:
        raise ActorDesconocido(f"«{actor}» no está en el catálogo de actores")


def _recientes(
    lector: LectorConversacion, menciones: Collection[c.Mencion], limite: int
) -> tuple[DetalleMencion, ...]:
    claves = [m.clave for m in sorted(menciones, key=lambda m: (m.fecha, m.clave), reverse=True)[:limite]]
    if not claves:
        return ()
    leidas = {d.clave: d for d in lector.detalle(claves)}
    return tuple(leidas[k] for k in claves if k in leidas)


def citas(claves: Collection[str], *, lector: LectorConversacion | None = None) -> dict[str, DetalleMencion]:
    """Lo necesario para citar cada afirmación (texto, medio, fecha, liga), por su clave. Lo usan las
    pantallas que muestran algo que sale de una afirmación (el verificador de cifras)."""
    pedidas = sorted(set(claves))
    return {d.clave: d for d in _actual(lector).detalle(pedidas)} if pedidas else {}


# --- menciones (RF-M3-01): «lo que dice X» y «lo que dicen de X», por separado


@dataclass(frozen=True)
class Menciones:
    actor: str
    periodo: Periodo
    base: c.Base
    dice: c.Conteo
    dice_por_tipo: dict[str, c.Conteo]
    dice_por_tema: dict[str, c.Conteo]
    ataques_y_defensas: dict[str, c.PorBlanco]  # tipo (ataque, defensa) → afirmaciones por blanco
    dicen_de: c.Conteo
    dicen_de_por_actor: dict[str, c.Conteo]  # quién lo dice
    dicen_de_por_tipo: dict[str, c.Conteo]
    recientes_dice: tuple[DetalleMencion, ...]
    recientes_dicen_de: tuple[DetalleMencion, ...]
    municipio: str | None  # cvegeo del filtro; None = todo el estado
    sin_municipio: int  # afirmaciones del actor (dice o dicen de él) del periodo que no traen municipio


def _en_municipio(menciones: Collection[c.Mencion], municipio: str | None) -> list[c.Mencion]:
    return [m for m in menciones if municipio is None or municipio in m.municipios]


def _menciones(
    lector: LectorConversacion,
    periodo_completo: list[c.Mencion],
    actor: str,
    per: Periodo,
    limite: int,
    municipio: str | None = None,
) -> Menciones:
    del_actor = {
        m.clave: m
        for m in (*c.lo_que_dice(periodo_completo, actor), *c.lo_que_dicen_de(periodo_completo, actor))
    }
    todas = _en_municipio(periodo_completo, municipio)
    dice = c.lo_que_dice(todas, actor)
    de = c.lo_que_dicen_de(todas, actor)
    return Menciones(
        municipio=municipio,
        sin_municipio=sum(1 for m in del_actor.values() if not m.municipios),
        actor=actor,
        periodo=per,
        base=c.base_calculo(todas, actor),
        dice=c.conteo_de(dice),
        dice_por_tipo=c.contar(dice, lambda m: [m.tipo]),
        dice_por_tema=c.contar(dice, lambda m: [m.tema]),
        ataques_y_defensas={tipo: x for (_, tipo), x in sorted(c.por_blanco(dice).items())},
        dicen_de=c.conteo_de(de),
        dicen_de_por_actor=c.contar(de, lambda m: [m.actor]),
        dicen_de_por_tipo=c.contar(de, lambda m: [m.tipo]),
        recientes_dice=_recientes(lector, dice, limite),
        recientes_dicen_de=_recientes(lector, de, limite),
    )


def lector_actual(lector: LectorConversacion | None = None) -> LectorConversacion:
    """El lector configurado (o el que se pasa): para las consultas que juntan varias lecturas en una."""
    return _actual(lector)


def menciones_de(
    ctx: Contexto,
    actor: str,
    per: Periodo,
    todas: Collection[c.Mencion],
    *,
    limite: int = 20,
    lector: LectorConversacion | None = None,
) -> Menciones:
    """Como `menciones`, sobre menciones ya leídas del periodo (para no releerlas por cada actor)."""
    _conocido(ctx, actor)
    return _menciones(_actual(lector), list(todas), actor, per, limite)


def menciones(
    ctx: Contexto,
    actor: str,
    per: Periodo,
    *,
    municipio: str | None = None,
    limite: int = 20,
    lector: LectorConversacion | None = None,
) -> Menciones:
    _conocido(ctx, actor)
    lec = _actual(lector)
    return _menciones(lec, lec.menciones(per.desde, per.hasta), actor, per, limite, municipio)


# --- narrativas (RF-M3-02): por actor, tema y mes, con su cambio; encuadres repetidos


@dataclass(frozen=True)
class Serie:
    actor: str
    tema: str
    total: c.Conteo
    puntos: tuple[c.PuntoNarrativa, ...]


@dataclass(frozen=True)
class Narrativas:
    periodo: Periodo
    total: c.Conteo
    series: tuple[Serie, ...]
    encuadres: tuple[c.Encuadre, ...]
    minimo_encuadre: int
    municipio: str | None = None  # cvegeo del filtro; None = todo el estado
    sin_municipio: int = 0  # afirmaciones del periodo (con los filtros de actor y tema) sin municipio


def narrativas(
    ctx: Contexto,
    per: Periodo,
    *,
    actor: str | None = None,
    tema: str | None = None,
    municipio: str | None = None,
    lector: LectorConversacion | None = None,
) -> Narrativas:
    if actor is not None:
        _conocido(ctx, actor)
    filtradas = [
        m
        for m in _actual(lector).menciones(per.desde, per.hasta)
        if (actor is None or m.actor == actor) and (tema is None or m.tema == tema)
    ]
    sin_municipio = sum(1 for m in filtradas if not m.municipios)
    todas = _en_municipio(filtradas, municipio)
    por_llave = c.agrupar(todas, lambda m: [(m.actor, m.tema)])
    series = [
        Serie(a, t, c.conteo_de(por_llave[(a, t)]), tuple(puntos))
        for (a, t), puntos in c.narrativa_mensual(todas, per.desde, per.hasta).items()
    ]
    series.sort(key=lambda s: (-s.total.afirmaciones, s.actor, s.tema))
    minimo = ctx.parametros.minimo_encuadre
    return Narrativas(
        per,
        c.conteo_de(todas),
        tuple(series),
        tuple(c.encuadres(todas, minimo)),
        minimo,
        municipio=municipio,
        sin_municipio=sin_municipio,
    )


# --- señales de posible actividad coordinada (RF-M3-05): solo para revisión humana (R6, R7)


@dataclass(frozen=True)
class DocumentoSenal:
    documento: str
    fecha: date
    medio: str
    medio_propio: bool
    titulo: str
    url: str


@dataclass(frozen=True)
class SenalLeida:
    senal: c.SenalCoordinada
    documentos: tuple[DocumentoSenal, ...]
    marca: str | None  # estado de la marca de revisión de la campaña, si ya se marcó


def senales_coordinadas(
    ctx: Contexto, per: Periodo, *, lector: LectorConversacion | None = None
) -> tuple[SenalLeida, ...]:
    """Grupos de boletín calculados en el momento sobre todos los textos de prensa (paquete incluido) con al
    menos `minimo_medios_coordinados` medios independientes en `dias_coordinacion` días; el medio propio va
    aparte y no completa el mínimo (R8). Entran las señales que terminan dentro del periodo."""
    lec = _actual(lector)
    p = ctx.parametros
    textos = lec.textos_prensa(per.desde - timedelta(days=p.dias_coordinacion), per.hasta)
    grupos = grupos_de_boletin(
        [TextoComparable(t.documento, t.fecha.isoformat(), t.texto) for t in textos], lec.parametros_boletin()
    )
    por_doc = {t.documento: t for t in textos}
    docs = [
        c.DocumentoGrupo(t.documento, grupos[t.documento], t.medio, t.medio_propio, t.fecha)
        for t in textos
        if t.documento in grupos
    ]
    marcas = lec.marcas(ctx.campana_id) if ctx.campana_id is not None else {}
    return tuple(
        SenalLeida(
            senal=s,
            documentos=tuple(
                DocumentoSenal(d, por_doc[d].fecha, por_doc[d].medio, por_doc[d].medio_propio,
                               por_doc[d].titulo, por_doc[d].url)
                for d in s.documentos
            ),
            marca=marcas.get(("grupo_boletin", s.grupo)),
        )
        for s in c.senales_coordinadas(docs, p.minimo_medios_coordinados, p.dias_coordinacion)
        if per.desde <= s.hasta <= per.hasta
    )  # fmt: skip


# --- alertas (ADR-019)


@dataclass(frozen=True)
class Alertas:
    semana: date
    fin: date
    regla: al.ReglaAlerta
    base: c.Conteo  # todo lo publicado en la semana evaluada
    alertas: tuple[al.Alerta, ...]
    coordinadas: tuple[SenalLeida, ...]


def alertas(
    ctx: Contexto, *, hoy: date, semana: date | None = None, lector: LectorConversacion | None = None
) -> Alertas:
    """Alertas de una semana cerrada (por omisión, la última): estatales y por municipio en bloques."""
    ultima = al.ultima_semana_cerrada(hoy)
    lunes = semana or ultima
    if lunes.weekday() != 0 or lunes > ultima:
        raise PeriodoNoValido("La semana se indica con su lunes y debe estar cerrada (de lunes a domingo)")
    p = ctx.parametros
    regla = al.ReglaAlerta(
        umbral=Decimal(p.umbral_alerta),
        semanas_previas=p.ventana_alerta_semanas,
        minimo=p.minimo_alerta,
        semanas_municipio=p.semanas_alerta_municipio,
    )
    fin = lunes + timedelta(days=6)
    desde = lunes - timedelta(weeks=regla.semanas_municipio * (regla.semanas_previas + 1))
    lec = _actual(lector)
    todas = lec.menciones(desde, fin)
    return Alertas(
        semana=lunes,
        fin=fin,
        regla=regla,
        base=c.conteo_de(m for m in todas if lunes <= m.fecha <= fin),
        alertas=tuple(al.evaluar(todas, lunes, regla)),
        coordinadas=senales_coordinadas(ctx, Periodo(lunes, fin), lector=lec),
    )


def catalogo(*, lector: LectorConversacion | None = None) -> CatalogoConversacion:
    """Temas vigentes (con su descripción) y orden de la concreción, para los entregables (E9, sesión 4)."""
    return _actual(lector).catalogo()


# --- ataques (E9, sesión 3): para la regla «ataque nuevo» de hallazgos


@dataclass(frozen=True)
class Ataques:
    ataques: tuple[c.Mencion, ...]  # afirmaciones de tipo ataque, con sus blancos ya separados
    comienzos: dict[str, date]  # primera fecha de publicación con datos de cada actor


def ataques(*, lector: LectorConversacion | None = None) -> Ataques:
    """Todos los ataques vigentes (sin ventana: la regla mira hacia atrás) y desde cuándo hay datos de cada
    actor, para que la regla diga cuándo no alcanzan para saber si un ataque es nuevo."""
    todas = _actual(lector).menciones(None, None)
    comienzos: dict[str, date] = {}
    for m in todas:
        comienzos[m.actor] = min(comienzos.get(m.actor, m.fecha), m.fecha)
    return Ataques(tuple(m for m in todas if m.tipo == "ataque"), comienzos)


# --- temas por actor (RF-M3-13): matriz, etiquetas y comparabilidad


@dataclass(frozen=True)
class FilaTema:
    tema: str
    descripcion: str
    con_ambito: bool
    excluido_de_vacio: bool
    etiquetas: tuple[str, ...]  # exclusivo, disputado, vacio
    celdas: dict[str, c.Celda]  # actor → celda


@dataclass(frozen=True)
class Temas:
    periodo: Periodo
    candidato: str | None
    contendientes: tuple[str, ...]
    filas: tuple[FilaTema, ...]
    bases: tuple[c.Base, ...]
    comparabilidad: c.Comparabilidad
    minimo_exclusivo: int


def _en_periodo(p: PropuestaLeida, per: Periodo) -> bool:
    return p.primera is None or p.ultima is None or (p.primera <= per.hasta and p.ultima >= per.desde)


def temas(ctx: Contexto, per: Periodo, *, lector: LectorConversacion | None = None) -> Temas:
    lec = _actual(lector)
    p = ctx.parametros
    cat = lec.catalogo()
    todas = lec.menciones(per.desde, per.hasta)
    propuestas = lec.propuestas()
    ligadas = {k for x in propuestas for k in x.afirmaciones}
    matriz = c.matriz_temas(
        todas,
        [c.PropuestaTema(x.clave, x.actor, x.tema, x.concrecion) for x in propuestas if _en_periodo(x, per)],
        ligadas,
        cat.orden_concrecion,
    )
    etiquetas = c.clasificar_temas(
        matriz,
        contendientes=ctx.contendientes,
        candidato=ctx.candidato or "",
        temas_con_ambito=cat.temas_con_ambito,
        excluidos_vacio=p.temas_excluidos_vacio,
        minimo_exclusivo=p.minimo_afirmaciones_tema,
    )
    filas = tuple(
        FilaTema(
            tema=t,
            descripcion=cat.temas.get(t, t),
            con_ambito=t in cat.temas_con_ambito,
            excluido_de_vacio=t in p.temas_excluidos_vacio,
            etiquetas=etiquetas.get(t, ()),
            celdas=dict(matriz[t]),
        )
        for t in sorted(matriz, key=lambda t: (-sum(x.afirmaciones for x in matriz[t].values()), t))
    )
    bases = tuple(c.base_calculo(todas, a) for a in ctx.contendientes)
    return Temas(
        periodo=per,
        candidato=ctx.candidato,
        contendientes=ctx.contendientes,
        filas=filas,
        bases=bases,
        comparabilidad=c.comparabilidad(bases, p.minimo_documentos_comparable, ctx.nombres),
        minimo_exclusivo=p.minimo_afirmaciones_tema,
    )


# --- propuestas de un actor (RF-M3-12): consolidadas y «por consolidar»


@dataclass(frozen=True)
class PropuestasActor:
    actor: str
    propuestas: tuple[PropuestaLeida, ...]
    por_consolidar: tuple[DetalleMencion, ...]  # afirmaciones de tipo propuesta o compromiso sin consolidar
    por_tema: dict[str, int]  # propuestas consolidadas por tema
    por_concrecion: dict[str, int]
    # Las afirmaciones que sostienen cada propuesta, para citar de dónde salió (nota o video, medio, fecha y
    # liga al párrafo o al minuto). Clave: la de la afirmación, como en `PropuestaLeida.afirmaciones`.
    respaldo: dict[str, DetalleMencion] = field(default_factory=dict)


def _por_consolidar(todas: Collection[c.Mencion], actor: str, ligadas: Collection[str]) -> list[c.Mencion]:
    return [m for m in todas if m.actor == actor and m.tipo in c.TIPOS_PROPUESTA and m.clave not in ligadas]


def propuestas_de(ctx: Contexto, actor: str, *, lector: LectorConversacion | None = None) -> PropuestasActor:
    _conocido(ctx, actor)
    lec = _actual(lector)
    todas = lec.propuestas()
    ligadas = {k for x in todas for k in x.afirmaciones}
    suyas = tuple(sorted((x for x in todas if x.actor == actor), key=lambda x: (x.tema, x.clave)))
    pendientes = _por_consolidar(lec.menciones(None, None), actor, ligadas)
    de_respaldo = sorted({k for x in suyas for k in x.afirmaciones})
    return PropuestasActor(
        actor=actor,
        propuestas=suyas,
        por_consolidar=_recientes(lec, pendientes, len(pendientes)),
        por_tema=dict(Counter(x.tema for x in suyas)),
        por_concrecion=dict(Counter(x.concrecion for x in suyas)),
        respaldo={d.clave: d for d in lec.detalle(de_respaldo)} if de_respaldo else {},
    )


# --- percepción (contrato 1.3): qué se dice de cada actor, partido o gobierno, por tono y por quién lo dice


TONOS = ("favorable", "desfavorable", "mixto")


@dataclass(frozen=True)
class ResumenPercepcion:
    sobre: str
    nombre: str
    tipo: str  # actor, partido o gobierno
    por_tono: dict[str, int]  # siempre con los tres tonos
    total: int


@dataclass(frozen=True)
class Percepcion:
    """Lo que se dice de alguien. El tono es la clasificación de quien extrae la nota, con su cita literal;
    VETA solo cuenta (R10, R11). «Partido propio» va aparte para que no infle el tono (regla 6 de la
    extracción): la pantalla lo separa con `por_quien`."""

    sobre: str | None  # None = todos los sujetos
    periodo: Periodo
    municipio: str | None
    total: int
    por_tono: dict[str, int]
    por_quien: dict[str, dict[str, int]]  # quien → tono → percepciones
    recientes: tuple[PercepcionLeida, ...]
    resumen: tuple[
        ResumenPercepcion, ...
    ]  # todos los sujetos del periodo (y municipio), sin el filtro `sobre`


def _por_tono(filas: Collection[PercepcionLeida]) -> dict[str, int]:
    cuenta = Counter(p.tono for p in filas)
    return {t: cuenta.get(t, 0) for t in TONOS}


def percepcion(
    per: Periodo,
    *,
    sobre: str | None = None,
    municipio: str | None = None,
    limite: int = 50,
    lector: LectorConversacion | None = None,
) -> Percepcion:
    todas = _actual(lector).percepciones(per.desde, per.hasta, municipio)
    suyas = [p for p in todas if sobre is None or p.sobre == sobre]
    por_sujeto: dict[str, list[PercepcionLeida]] = {}
    for p in todas:
        por_sujeto.setdefault(p.sobre, []).append(p)
    quienes = sorted({p.quien for p in suyas})
    return Percepcion(
        sobre=sobre,
        periodo=per,
        municipio=municipio,
        total=len(suyas),
        por_tono=_por_tono(suyas),
        por_quien={q: _por_tono([p for p in suyas if p.quien == q]) for q in quienes},
        recientes=tuple(sorted(suyas, key=lambda p: (p.fecha, p.id), reverse=True)[:limite]),
        resumen=tuple(
            sorted(
                (
                    ResumenPercepcion(k, v[0].sobre_nombre, v[0].sobre_tipo, _por_tono(v), len(v))
                    for k, v in por_sujeto.items()
                ),
                key=lambda r: (r.tipo, -r.total, r.nombre),
            )
        ),
    )


# --- anuncios y gasto (RF-M3-11): rango publicado por la Biblioteca, sin datos de quienes los ven (R4, R5)


@dataclass(frozen=True)
class Gasto:
    """Suma de los rangos que publica la Biblioteca para cada anuncio (todo su tiempo activo, no solo el
    periodo). `maximo` es None si algún rango no tiene tope."""

    moneda: str
    anuncios: int
    con_gasto: int
    minimo: Decimal
    maximo: Decimal | None


def gasto(anuncios: Collection[AnuncioLeido]) -> tuple[Gasto, ...]:
    salida = []
    for moneda in sorted({a.moneda for a in anuncios}):
        suyos = [a for a in anuncios if a.moneda == moneda]
        con = [a for a in suyos if a.gasto_minimo is not None]
        sin_tope = any(a.gasto_maximo is None for a in con)
        salida.append(
            Gasto(
                moneda=moneda,
                anuncios=len(suyos),
                con_gasto=len(con),
                minimo=sum((a.gasto_minimo or Decimal(0) for a in con), Decimal(0)),
                maximo=None if sin_tope else sum((a.gasto_maximo or Decimal(0) for a in con), Decimal(0)),
            )
        )
    return tuple(salida)


# --- ficha de rival y actividad


@dataclass(frozen=True)
class Rival:
    actor: str
    periodo: Periodo
    candidato: str | None
    base_candidato: c.Base | None
    comparabilidad: c.Comparabilidad
    menciones: Menciones
    propuestas: int
    propuestas_por_concrecion: dict[str, int]
    por_consolidar: int
    encuadres: tuple[c.Encuadre, ...]
    visitas: VisitasDeActor
    gasto: tuple[Gasto, ...]


def rival(
    ctx: Contexto,
    actor: str,
    per: Periodo,
    *,
    limite: int = 10,
    lector: LectorConversacion | None = None,
    visitas: FuenteVisitas | None = None,
) -> Rival:
    _conocido(ctx, actor)
    lec = _actual(lector)
    todas = lec.menciones(per.desde, per.hasta)
    m = _menciones(lec, todas, actor, per, limite)
    bases = [m.base]
    base_cand = None
    if ctx.candidato and ctx.candidato != actor:
        base_cand = c.base_calculo(todas, ctx.candidato)
        bases.insert(0, base_cand)
    propuestas = lec.propuestas()
    ligadas = {k for x in propuestas for k in x.afirmaciones}
    suyas = [x for x in propuestas if x.actor == actor and _en_periodo(x, per)]
    return Rival(
        actor=actor,
        periodo=per,
        candidato=ctx.candidato,
        base_candidato=base_cand,
        comparabilidad=c.comparabilidad(bases, ctx.parametros.minimo_documentos_comparable, ctx.nombres),
        menciones=m,
        propuestas=len(suyas),
        propuestas_por_concrecion=dict(Counter(x.concrecion for x in suyas)),
        por_consolidar=len(_por_consolidar(todas, actor, ligadas)),
        encuadres=tuple(e for e in c.encuadres(todas, ctx.parametros.minimo_encuadre) if e.actor == actor),
        visitas=_fuente_visitas(visitas)(actor, per.desde, per.hasta),
        gasto=gasto(lec.anuncios(actor, per.desde, per.hasta)),
    )


@dataclass(frozen=True)
class Actividad:
    actor: str
    periodo: Periodo
    semanas: tuple[tuple[date, c.Conteo], ...]  # lo que dice, por semana (lunes), con las vacías en cero
    visitas: VisitasDeActor
    anuncios: tuple[AnuncioLeido, ...]
    gasto: tuple[Gasto, ...]


def actividad(
    ctx: Contexto,
    actor: str,
    per: Periodo,
    *,
    lector: LectorConversacion | None = None,
    visitas: FuenteVisitas | None = None,
) -> Actividad:
    _conocido(ctx, actor)
    lec = _actual(lector)
    dice = c.lo_que_dice(lec.menciones(per.desde, per.hasta), actor)
    por_semana = c.agrupar(dice, lambda m: [c.semana(m.fecha)])
    lunes = c.semana(per.desde)
    semanas = []
    while lunes <= per.hasta:
        semanas.append((lunes, c.conteo_de(por_semana.get(lunes, []))))
        lunes += timedelta(weeks=1)
    anuncios = tuple(lec.anuncios(actor, per.desde, per.hasta))
    return Actividad(
        actor=actor,
        periodo=per,
        semanas=tuple(semanas),
        visitas=_fuente_visitas(visitas)(actor, per.desde, per.hasta),
        anuncios=anuncios,
        gasto=gasto(anuncios),
    )
