"""Rutas de la conversación del Módulo 3 (E9, sesión 2): `/api/entorno/...`.

Menciones, narrativas, alertas, temas, propuestas, ficha de rival y actividad de un actor. Exigen sesión con
segundo factor y una campaña activa (sus parámetros, su candidato y sus rivales). Todo es señal de quien
publica, nunca medición de opinión (R10): cada respuesta trae el aviso, su periodo, sus absolutos y el medio
propio aparte (R8, R11). Las señales de posible actividad coordinada son solo para revisión humana (R6, R7).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from django.http import HttpRequest
from django.utils import timezone
from ninja import Field, Path, Query, Router, Schema
from ninja.errors import HttpError

from veta.entorno.adaptadores.orm.lector_verificacion import LectorVerificacionOrm
from veta.entorno.adaptadores.orm.repositorio_marcas import RepositorioMarcasOrm
from veta.entorno.aplicacion import consultas_verificacion, marcas
from veta.entorno.aplicacion import conversacion as app
from veta.entorno.aplicacion import lectura as app_lectura
from veta.entorno.dominio.marcas import AVISO_NOTA, NOTA_MAXIMA, EntradaMarca
from veta.territorial.aplicacion import valores_oficiales

router = Router(tags=["entorno"])
_CLAVE = r"^[a-z][a-z0-9_]{0,59}$"
_CVEGEO = r"^\d{5}$"  # clave INEGI del municipio


def _contexto(request: HttpRequest) -> app.Contexto:
    contexto = getattr(request, "campanas_contexto", [])
    if not contexto:
        raise HttpError(403, "Elige una campaña activa para ver la conversación")
    return app.contexto(int(contexto[0]))


def _periodo(ctx: app.Contexto, desde: date | None, hasta: date | None, todo: bool = False) -> app.Periodo:
    """Sin fechas, la ventana del discurso; con `todo`, desde la primera afirmación (UI-08, «Todo»)."""
    if todo:
        return app.periodo_completo(hasta or timezone.localdate())
    try:
        return app.periodo(desde, hasta, hoy=timezone.localdate(), dias=ctx.parametros.ventana_discurso_dias)
    except app.PeriodoNoValido as error:
        raise HttpError(422, str(error)) from error


# --- piezas comunes


class PeriodoSalida(Schema):
    desde: date
    hasta: date


class ConteoSalida(Schema):
    afirmaciones: int
    documentos: int
    afirmaciones_medio_propio: int
    documentos_medio_propio: int
    independientes: int
    claves: list[str]  # afirmaciones que sostienen el conteo (evidencia)


class BaseSalida(Schema):
    actor: str
    documentos: int
    afirmaciones: int
    documentos_medio_propio: int
    primera: date | None
    ultima: date | None
    fuentes: list[tuple[str, int]]  # (tipo de documento, documentos)


class ComparabilidadSalida(Schema):
    comparable: bool
    motivos: list[str]  # pocos_documentos, fuentes_distintas
    texto: str


class PorBlancoSalida(Schema):
    afirmaciones: int
    blancos: dict[str, int]


class CitaSalida(Schema):
    clave: str
    actor: str
    tipo: str
    tema: str
    forma: str
    texto: str
    localizador: str
    estado_verificacion: str
    documento: str
    titulo: str
    medio: str
    medio_propio: bool
    url: str
    fecha: date
    enlace: str  # liga al original: YouTube con `t=`, prensa con fragmento de texto del párrafo
    municipios: list[str]  # nombres


def citas_salida(claves: list[str]) -> dict[str, CitaSalida]:
    """Las citas de unas afirmaciones, por su clave, ya como esquema de salida."""
    return {k: CitaSalida.model_validate(d, from_attributes=True) for k, d in app.citas(claves).items()}


# --- menciones


class MencionesSalida(Schema):
    aviso: str = app.AVISO_R10
    actor: str
    periodo: PeriodoSalida
    base: BaseSalida
    dice: ConteoSalida
    dice_por_tipo: dict[str, ConteoSalida]
    dice_por_tema: dict[str, ConteoSalida]
    ataques_y_defensas: dict[str, PorBlancoSalida]
    dicen_de: ConteoSalida
    dicen_de_por_actor: dict[str, ConteoSalida]
    dicen_de_por_tipo: dict[str, ConteoSalida]
    recientes_dice: list[CitaSalida]
    recientes_dicen_de: list[CitaSalida]
    municipio: str | None  # filtro; None = todo el estado
    sin_municipio: int  # afirmaciones del actor en el periodo que no traen municipio


@router.get(
    "/entorno/menciones",
    response=MencionesSalida,
    summary="Lo que dice un actor y lo que dicen de él, por separado (señales de quien publica)",
)
def menciones(
    request: HttpRequest,
    actor: str = Query(..., pattern=_CLAVE),
    desde: date | None = None,
    hasta: date | None = None,
    todo: bool = False,
    municipio: str | None = Query(None, pattern=_CVEGEO),
    limite: int = Query(
        20,
        ge=1,
        le=500,
        description="Cuántas citas recientes de cada lado (lo que dice y lo que dicen de él)",
    ),
) -> app.Menciones:
    ctx = _contexto(request)
    try:
        return app.menciones(
            ctx, actor, _periodo(ctx, desde, hasta, todo), municipio=municipio, limite=limite
        )
    except app.ActorDesconocido as error:
        raise HttpError(404, str(error)) from error


# --- narrativas


class PuntoSalida(Schema):
    mes: str
    conteo: ConteoSalida
    cambio: int | None


class SerieSalida(Schema):
    actor: str
    tema: str
    total: ConteoSalida
    puntos: list[PuntoSalida]


class EncuadreSalida(Schema):
    actor: str
    subtema: str
    variantes: list[str]
    temas: list[str]
    conteo: ConteoSalida
    primera: date
    ultima: date


class NarrativasSalida(Schema):
    aviso: str = app.AVISO_R10
    periodo: PeriodoSalida
    total: ConteoSalida
    series: list[SerieSalida]
    encuadres: list[EncuadreSalida]
    minimo_encuadre: int
    municipio: str | None
    sin_municipio: int  # afirmaciones del periodo (con los filtros de actor y tema) sin municipio


@router.get(
    "/entorno/narrativas",
    response=NarrativasSalida,
    summary="Narrativas por actor, tema y mes con su cambio, y encuadres que un actor repite",
)
def narrativas(
    request: HttpRequest,
    desde: date | None = None,
    hasta: date | None = None,
    todo: bool = False,
    actor: str | None = Query(None, pattern=_CLAVE),
    tema: str | None = Query(None, pattern=_CLAVE),
    municipio: str | None = Query(None, pattern=_CVEGEO),
) -> app.Narrativas:
    ctx = _contexto(request)
    try:
        return app.narrativas(
            ctx, _periodo(ctx, desde, hasta, todo), actor=actor, tema=tema, municipio=municipio
        )
    except app.ActorDesconocido as error:
        raise HttpError(404, str(error)) from error


# --- alertas y señales de posible actividad coordinada


class ReglaSalida(Schema):
    umbral: Decimal
    semanas_previas: int
    minimo: int
    semanas_municipio: int


class AlertaSalida(Schema):
    alcance: str  # estatal o municipal
    dimension: str  # actor (lo que dice), sobre (lo que dicen de él) o tema
    sujeto: str
    cvegeo: str | None
    inicio: date
    fin: date
    conteo: int
    previos: list[int]
    promedio: Decimal
    umbral: Decimal
    medio_propio: int
    claves: list[str]
    documentos: list[str]


class DocumentoSenalSalida(Schema):
    documento: str
    fecha: date
    medio: str
    medio_propio: bool
    titulo: str
    url: str


class SenalSalida(Schema):
    grupo: str
    desde: date
    hasta: date
    medios: list[str]  # independientes
    medios_propios: list[str]  # aparte; no completan el mínimo (R8)
    documentos: list[DocumentoSenalSalida]
    marca: str | None


class AlertasSalida(Schema):
    aviso: str = app.AVISO_R10
    semana: date
    fin: date
    regla: ReglaSalida
    base: ConteoSalida
    alertas: list[AlertaSalida]
    coordinadas: list[SenalSalida]
    # Qué se dijo, no solo cuánto (solo con `citas=true`): las CITAS_POR_ALERTA afirmaciones más recientes
    # de cada alerta, por su clave.
    citas: dict[str, CitaSalida]


CITAS_POR_ALERTA = 6  # la pantalla elige las dos con más sustancia


def _citas_recientes(alertas: list[Any]) -> dict[str, CitaSalida]:
    """Las afirmaciones más recientes de cada alerta (las claves vienen ordenadas por clave, no por fecha)."""
    detalle = app.citas([k for a in alertas for k in a.claves])
    elegidas = {
        d.clave
        for a in alertas
        for d in sorted(
            (detalle[k] for k in a.claves if k in detalle), key=lambda d: (d.fecha, d.clave), reverse=True
        )[:CITAS_POR_ALERTA]
    }
    return {k: CitaSalida.model_validate(detalle[k], from_attributes=True) for k in sorted(elegidas)}


@router.get(
    "/entorno/alertas",
    response=AlertasSalida,
    summary="Alertas de una semana cerrada (ADR-019) y señales de posible actividad coordinada para revisar",
)
def alertas(
    request: HttpRequest,
    semana: date | None = None,
    citas: bool = Query(False, description="Agregar las frases más recientes de cada alerta (Entorno)"),
) -> AlertasSalida:
    ctx = _contexto(request)
    try:
        r = app.alertas(ctx, hoy=timezone.localdate(), semana=semana)
    except app.PeriodoNoValido as error:
        raise HttpError(422, str(error)) from error
    return AlertasSalida(
        semana=r.semana,
        fin=r.fin,
        regla=ReglaSalida.model_validate(r.regla, from_attributes=True),
        base=ConteoSalida.model_validate(r.base, from_attributes=True),
        alertas=[AlertaSalida.model_validate(a, from_attributes=True) for a in r.alertas],
        coordinadas=[_senal(s) for s in r.coordinadas],
        citas=_citas_recientes(list(r.alertas)) if citas else {},
    )


def _senal(s: app.SenalLeida) -> SenalSalida:
    return SenalSalida(
        grupo=s.senal.grupo,
        desde=s.senal.desde,
        hasta=s.senal.hasta,
        medios=list(s.senal.medios),
        medios_propios=list(s.senal.medios_propios),
        documentos=[DocumentoSenalSalida.model_validate(d, from_attributes=True) for d in s.documentos],
        marca=s.marca,
    )


# --- temas por actor


class CeldaSalida(Schema):
    afirmaciones: int
    documentos: int
    afirmaciones_medio_propio: int
    propuestas: int
    por_consolidar: list[str]
    concrecion: str | None
    propone: bool


class FilaTemaSalida(Schema):
    tema: str
    descripcion: str
    con_ambito: bool
    excluido_de_vacio: bool
    etiquetas: list[str]
    celdas: dict[str, CeldaSalida]


class TemasSalida(Schema):
    aviso: str = app.AVISO_R10
    periodo: PeriodoSalida
    candidato: str | None
    contendientes: list[str]
    filas: list[FilaTemaSalida]
    bases: list[BaseSalida]
    comparabilidad: ComparabilidadSalida
    minimo_exclusivo: int


@router.get(
    "/entorno/temas",
    response=TemasSalida,
    summary="Temas por actor con propuestas y «por consolidar»: exclusivos, disputados y vacíos",
)
def temas(
    request: HttpRequest, desde: date | None = None, hasta: date | None = None, todo: bool = False
) -> app.Temas:
    ctx = _contexto(request)
    return app.temas(ctx, _periodo(ctx, desde, hasta, todo))


# --- propuestas de un actor


class PropuestaConsolidadaSalida(Schema):
    clave: str
    actor: str
    tema: str
    concrecion: str
    descripcion: str
    afirmaciones: list[str]
    municipios: list[str]
    primera: date | None
    ultima: date | None


class PropuestasActorSalida(Schema):
    actor: str
    propuestas: list[PropuestaConsolidadaSalida]
    por_consolidar: list[CitaSalida]
    por_tema: dict[str, int]
    por_concrecion: dict[str, int]
    respaldo: dict[str, CitaSalida]  # afirmación → de dónde salió (nota o video, medio, fecha, liga)


@router.get(
    "/entorno/propuestas/{actor}",
    response=PropuestasActorSalida,
    summary="Propuestas consolidadas de un actor y afirmaciones de propuesta aún por consolidar",
)
def propuestas(request: HttpRequest, actor: str = Path(..., pattern=_CLAVE)) -> app.PropuestasActor:
    try:
        return app.propuestas_de(_contexto(request), actor)
    except app.ActorDesconocido as error:
        raise HttpError(404, str(error)) from error


# --- percepción (contrato 1.3)


class PercepcionCitaSalida(Schema):
    id: int
    sobre: str
    sobre_nombre: str
    tono: str
    quien: str
    tema: str
    tema_descripcion: str
    asunto: str
    cita: str
    cita_verificada: bool
    fecha: date
    documento_tipo: str
    documento_titulo: str
    medio: str
    medio_propio: bool
    cvegeo: str | None


class ResumenPercepcionSalida(Schema):
    sobre: str
    nombre: str
    tipo: str
    por_tono: dict[str, int]
    total: int


class PercepcionSalida(Schema):
    aviso: str = app.AVISO_R10
    sobre: str | None
    periodo: PeriodoSalida
    municipio: str | None
    total: int
    por_tono: dict[str, int]
    por_quien: dict[str, dict[str, int]]
    recientes: list[PercepcionCitaSalida]
    resumen: list[ResumenPercepcionSalida]


@router.get(
    "/entorno/percepcion",
    response=PercepcionSalida,
    summary="Lo que se dice de un actor, partido o gobierno: tono y quién lo dice (sin notas ni URL, R5)",
)
def percepcion(
    request: HttpRequest,
    sobre: str | None = Query(None, pattern=_CLAVE),
    desde: date | None = None,
    hasta: date | None = None,
    todo: bool = False,
    municipio: str | None = Query(None, pattern=_CVEGEO),
    limite: int = Query(50, ge=0, le=500, description="Cuántas citas recientes (0 = solo los conteos)"),
) -> app.Percepcion:
    ctx = _contexto(request)
    return app.percepcion(_periodo(ctx, desde, hasta, todo), sobre=sobre, municipio=municipio, limite=limite)


# --- modo lectura (9 dic 2026): lo que el candidato lee en dos minutos


class MovidaSalida(Schema):
    alcance: str
    dimension: str
    sujeto: str
    cvegeo: str | None
    conteo: int
    previos: list[int]
    promedio: str
    frase: CitaSalida | None


class DeCandidatoSalida(Schema):
    total: int
    por_tono: dict[str, int]
    favorables_de_su_partido: int
    en_contra: list[PercepcionCitaSalida]
    a_favor_fuera_de_su_partido: list[PercepcionCitaSalida]
    lo_nombran_rivales: int


class CifraDiferenteSalida(Schema):
    cifra_id: str
    valor: str
    valor_maximo: str | None
    unidad: str
    valor_oficial: str
    diferencia_relativa: str | None
    indicador: str
    fuente: str
    fecha: date
    cita: CitaSalida | None


class VersionSalida(Schema):
    valor: str
    valor_maximo: str | None
    unidad: str
    fecha: date
    cita: CitaSalida | None


class DatoConVersionesSalida(Schema):
    clave: str
    valores_distintos: int
    versiones: list[VersionSalida]


class TemaPropuestaSalida(Schema):
    tema: str
    descripcion: str
    quienes: list[tuple[str, str | None]]  # (actor, concreción más alta)


class RivalLecturaSalida(Schema):
    actor: str
    afirmaciones: int
    ultima: date | None
    frase: CitaSalida | None
    por_tono: dict[str, int]
    en_contra: PercepcionCitaSalida | None
    propuestas: int


class LecturaSalida(Schema):
    aviso: str = app.AVISO_R10
    semana: date
    fin: date
    periodo: PeriodoSalida
    candidato: str | None
    movidas: list[MovidaSalida]
    de_candidato: DeCandidatoSalida | None
    difieren: list[CifraDiferenteSalida]
    versiones: list[DatoConVersionesSalida]
    te_ganan: list[TemaPropuestaSalida]
    solo_suyos: list[TemaPropuestaSalida]
    rivales: list[RivalLecturaSalida]


def _consistencia(actor: str) -> consultas_verificacion.Consistencia:
    return consultas_verificacion.consistencia(
        LectorVerificacionOrm(), actor, valores_oficiales.valores_por_id
    )


@router.get(
    "/entorno/lectura",
    response=LecturaSalida,
    summary="Modo lectura: lo que se movió, lo que dicen del candidato, sus flancos y sus rivales",
)
def lectura(
    request: HttpRequest, desde: date | None = None, hasta: date | None = None, todo: bool = False
) -> app_lectura.Lectura:
    ctx = _contexto(request)
    return app_lectura.lectura(
        ctx, _periodo(ctx, desde, hasta, todo), hoy=timezone.localdate(), consistencia=_consistencia
    )


# --- ficha de rival y actividad


class VisitaActorSalida(Schema):
    evento_id: str
    fecha: date
    fecha_es_publicacion: bool
    tipo: str
    cvegeo: str | None
    localidad: str | None
    acompana: bool
    doc_id: str
    titulo: str | None
    url: str | None
    medio: str | None
    medio_propio: bool


class VisitasActorSalida(Schema):
    total: int
    municipios: list[tuple[str, int]]
    con_fecha_de_publicacion: int
    primera: date | None
    ultima: date | None
    visitas: list[VisitaActorSalida]


class GastoSalida(Schema):
    moneda: str
    anuncios: int
    con_gasto: int
    minimo: Decimal
    maximo: Decimal | None  # None: algún rango publicado no tiene tope


class RivalSalida(Schema):
    aviso: str = app.AVISO_R10
    actor: str
    periodo: PeriodoSalida
    candidato: str | None
    base_candidato: BaseSalida | None
    comparabilidad: ComparabilidadSalida
    menciones: MencionesSalida
    propuestas: int
    propuestas_por_concrecion: dict[str, int]
    por_consolidar: int
    encuadres: list[EncuadreSalida]
    visitas: VisitasActorSalida
    gasto: list[GastoSalida]


@router.get(
    "/entorno/rivales/{actor}",
    response=RivalSalida,
    summary="Ficha de un rival: discurso, ataques, propuestas, encuadres, visitas y gasto publicado",
)
def rival(
    request: HttpRequest,
    actor: str = Path(..., pattern=_CLAVE),
    desde: date | None = None,
    hasta: date | None = None,
    todo: bool = False,
) -> app.Rival:
    ctx = _contexto(request)
    try:
        return app.rival(ctx, actor, _periodo(ctx, desde, hasta, todo))
    except app.ActorDesconocido as error:
        raise HttpError(404, str(error)) from error


class SemanaSalida(Schema):
    semana: date
    conteo: ConteoSalida


class AnuncioSalida(Schema):
    anuncio_id: str
    actor: str
    anunciante: str
    pagado_por: str
    fecha_inicio: date
    fecha_fin: date | None
    gasto_minimo: Decimal | None
    gasto_maximo: Decimal | None
    moneda: str
    tema: str | None
    resumen: str
    url_biblioteca: str
    capturado_en: date
    plataformas: list[str]


class ActividadSalida(Schema):
    aviso: str = app.AVISO_R10
    actor: str
    periodo: PeriodoSalida
    semanas: list[SemanaSalida]
    visitas: VisitasActorSalida
    anuncios: list[AnuncioSalida]
    gasto: list[GastoSalida]


@router.get(
    "/entorno/actividad/{actor}",
    response=ActividadSalida,
    summary="Actividad pública de un actor: lo que dice por semana, visitas y anuncios (sin su público)",
)
def actividad(
    request: HttpRequest,
    actor: str = Path(..., pattern=_CLAVE),
    desde: date | None = None,
    hasta: date | None = None,
    todo: bool = False,
) -> ActividadSalida:
    ctx = _contexto(request)
    try:
        r = app.actividad(ctx, actor, _periodo(ctx, desde, hasta, todo))
    except app.ActorDesconocido as error:
        raise HttpError(404, str(error)) from error
    return ActividadSalida(
        actor=r.actor,
        periodo=PeriodoSalida(desde=r.periodo.desde, hasta=r.periodo.hasta),
        semanas=[
            SemanaSalida(semana=s, conteo=ConteoSalida.model_validate(x, from_attributes=True))
            for s, x in r.semanas
        ],
        visitas=VisitasActorSalida.model_validate(r.visitas, from_attributes=True),
        anuncios=[AnuncioSalida.model_validate(a, from_attributes=True) for a in r.anuncios],
        gasto=[GastoSalida.model_validate(g, from_attributes=True) for g in r.gasto],
    )


# --- marcas de revisión (RF-M3-05): solo para revisión humana (R6, R7)


class MarcaRevisionEntrada(Schema):
    tipo: str = Field(..., pattern=_CLAVE)  # posible_desinformacion o posible_actividad_coordinada
    motivo: str = Field(..., pattern=_CLAVE)
    objeto_tipo: str = Field(..., pattern=_CLAVE)
    objeto_clave: str = Field(..., min_length=1, max_length=200)
    nota: str = Field("", max_length=NOTA_MAXIMA)  # sin nombres ni datos de personas (R2, R4)


class EstadoMarcaEntrada(Schema):
    estado: str = Field(..., pattern=_CLAVE)  # marcada o descartada


class MarcaRevisionSalida(Schema):
    id: int
    tipo: str
    motivo: str
    estado: str
    objeto_tipo: str
    objeto_clave: str
    nota: str
    creado_en: datetime
    revisado_en: datetime | None


class MarcasRevisionSalida(Schema):
    aviso: str = AVISO_NOTA
    marcas: list[MarcaRevisionSalida]


def _campana(request: HttpRequest) -> int:
    contexto = getattr(request, "campanas_contexto", [])
    if not contexto:
        raise HttpError(403, "Elige una campaña activa: las marcas son de cada campaña")
    return int(contexto[0])


def _marca(campana: int, marca_id: int) -> MarcaRevisionSalida:
    (m,) = [x for x in marcas.listar(RepositorioMarcasOrm(), campana) if x.id == marca_id]
    return MarcaRevisionSalida.model_validate(m, from_attributes=True)


@router.get("/entorno/marcas", response=MarcasRevisionSalida, summary="Marcas de revisión de la campaña")
def listar_marcas(request: HttpRequest) -> MarcasRevisionSalida:
    lista = marcas.listar(RepositorioMarcasOrm(), _campana(request))
    return MarcasRevisionSalida(
        marcas=[MarcaRevisionSalida.model_validate(m, from_attributes=True) for m in lista]
    )


@router.post(
    "/entorno/marcas",
    response=MarcaRevisionSalida,
    summary="Marcar para revisión (posible desinformación o actividad coordinada); no responde a nada",
)
def marcar(request: HttpRequest, entrada: MarcaRevisionEntrada) -> MarcaRevisionSalida:
    campana = _campana(request)
    e = EntradaMarca(entrada.tipo, entrada.motivo, entrada.objeto_tipo, entrada.objeto_clave, entrada.nota)
    try:
        marca_id = marcas.marcar(
            RepositorioMarcasOrm(), campana, e, usuario_id=getattr(request.user, "pk", None)
        )
    except marcas.MarcaInvalida as error:
        raise HttpError(422, str(error)) from error
    except marcas.NoEncontrada as error:
        raise HttpError(404, str(error)) from error
    except marcas.MarcaRepetida as error:
        raise HttpError(409, str(error)) from error
    return _marca(campana, marca_id)


@router.post("/entorno/marcas/{marca_id}/estado", response=MarcaRevisionSalida, summary="Revisar una marca")
def revisar_marca(request: HttpRequest, marca_id: int, entrada: EstadoMarcaEntrada) -> MarcaRevisionSalida:
    campana = _campana(request)
    try:
        marcas.cambiar_estado(
            RepositorioMarcasOrm(),
            campana,
            marca_id,
            entrada.estado,
            usuario_id=getattr(request.user, "pk", None),
        )
    except marcas.MarcaInvalida as error:
        raise HttpError(422, str(error)) from error
    except marcas.NoEncontrada as error:
        raise HttpError(404, str(error)) from error
    return _marca(campana, marca_id)
