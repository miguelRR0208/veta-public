"""Rutas estatales de gira (E11): visitas del estado, cobertura contra prioridad (UI-07) y demanda (UI-14).

- `/gira/visitas`: capa pública (sin campaña); filtros de actor, municipio y periodo. Es lo que publica la
  prensa, no la agenda de nadie; la fecha de una nota se marca (R11) y el medio propio también (R8).
- `/gira/cobertura`: de la campaña activa (403 sin ella); el candidato por omisión o un rival.
- `/demanda`: rankings de todo el estado sin campaña; con campaña activa trae además el cruce con los
  indicadores que la campaña asignó a cada tema. Cada cifra es un número de documentos con su medio propio
  aparte y la nota R10; no hay nombres de personas (R5) ni texto de las notas. Rediseño del 3 dic 2026: los
  problemas concretos (asunto) por amplitud, el resumen por municipio en oraciones, lo sin cobertura y el
  apartado de redes, con los filtros «quién lo dice» y «fuente». La única cita es un fragmento ya
  anonimizado y verificado contra su párrafo.
- `/demanda/redes` (4 dic 2026): «Lo que se comenta», las citas verificadas de redes por grupo o página, de
  10 en 10 con un cursor (`despues_de`), con los filtros de la pantalla más fuente, municipio y tema. Sin
  nombres de usuarios, ligas ni notas (R5).
Las fracciones viajan como texto decimal.
"""

from datetime import date
from decimal import Decimal
from fractions import Fraction

from django.conf import settings
from django.http import HttpRequest
from django.utils import timezone
from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from veta.gira.aplicacion import consultas
from veta.gira.dominio.citas_redes import CITAS_POR_PAGINA, CITAS_POR_PAGINA_MAXIMO
from veta.gira.dominio.cobertura import Conteo
from veta.gira.dominio.demanda import Grupo
from veta.gira.dominio.problemas import FUENTES, QUIEN, Problema
from veta.gira.puertos.consultas import BaseActor

router = Router(tags=["gira"])
SIN_CAMPANA = {403: dict[str, str]}


def _campana(request: HttpRequest) -> int | None:
    contexto = getattr(request, "campanas_contexto", [])
    return contexto[0] if contexto else None


def _texto(valor: Fraction | float | None, decimales: int = 4) -> str | None:
    if valor is None:
        return None
    """Decimal fijo, sin ceros de relleno ni notación científica (Decimal.normalize() da 1E+1)."""
    if isinstance(valor, Fraction):
        d = Decimal(valor.numerator) / Decimal(valor.denominator)
    else:
        d = Decimal(str(valor))
    texto = format(d.quantize(Decimal(1).scaleb(-decimales)), "f")
    return texto.rstrip("0").rstrip(".") if "." in texto else texto


def _conteo(c: Conteo) -> dict[str, int]:
    return dict(c)


# ------------------------------------------------------------------------------------------------ visitas


class VisitaEstadoSalida(Schema):
    evento_id: str
    actor_clave: str
    actor_nombre: str
    acompana: bool = Field(description="El actor del filtro aparece como acompañante, no encabeza")
    fecha: date
    fecha_es_publicacion: bool = Field(description="La fecha es la de la nota, no la del evento (R11)")
    tipo: str
    cvegeo: str
    municipio: str
    localidad: str | None
    con_quien: list[str]
    temas: dict[str, int] = Field(
        description="Temas de las afirmaciones del documento hechas por sus actores"
    )
    doc_id: str
    documento_titulo: str | None
    documento_url: str | None
    medio: str | None
    medio_propio: bool


class MesSalida(Schema):
    mes: str
    visitas: int


class VisitasEstadoSalida(Schema):
    aviso: str
    total: int
    con_fecha_de_publicacion: int
    en_medio_propio: int
    municipios: int
    por_mes: list[MesSalida]
    visitas: list[VisitaEstadoSalida]


@router.get(
    "/gira/visitas",
    response={200: VisitasEstadoSalida, 400: dict[str, str]},
    summary="Visitas públicas de todo el estado, con filtros de actor, municipio y periodo",
)
def visitas(
    request: HttpRequest,
    actor: str | None = Query(None, pattern=r"^[a-z][a-z0-9_]{0,59}$"),
    municipio: str | None = Query(None, pattern=r"^\d{5}$"),
    desde: date | None = None,
    hasta: date | None = None,
) -> VisitasEstadoSalida:
    if desde and hasta and desde > hasta:
        raise HttpError(400, "El periodo termina antes de empezar")
    r = consultas.visitas_estado(actor, municipio, desde, hasta)
    return VisitasEstadoSalida(
        aviso=consultas.AVISO_GIRA,
        total=r.total,
        con_fecha_de_publicacion=r.con_fecha_de_publicacion,
        en_medio_propio=r.en_medio_propio,
        municipios=r.municipios,
        por_mes=[MesSalida(mes=m, visitas=n) for m, n in r.por_mes],
        visitas=[
            VisitaEstadoSalida(
                evento_id=x.visita.evento_id,
                actor_clave=x.visita.actor.clave,
                actor_nombre=x.visita.actor.nombre,
                acompana=x.visita.acompana,
                fecha=x.visita.fecha,
                fecha_es_publicacion=x.visita.fecha_es_publicacion,
                tipo=x.visita.tipo,
                cvegeo=x.visita.cvegeo or "",
                municipio=x.municipio,
                localidad=x.visita.localidad,
                con_quien=list(x.visita.con_quien),
                temas=_conteo(x.temas),
                doc_id=x.visita.doc_id,
                documento_titulo=x.visita.documento_titulo,
                documento_url=x.visita.documento_url,
                medio=x.visita.medio,
                medio_propio=x.visita.medio_propio,
            )
            for x in r.visitas
        ],
    )


# ------------------------------------------------------------------------------------------------ cobertura


class ActorGiraSalida(Schema):
    clave: str
    nombre: str
    es_candidato: bool


class BaseCoberturaActorSalida(Schema):
    periodo_inicio: date
    periodo_fin: date
    documentos: int
    minimo: int
    suficiente: bool
    aviso: str | None


class PrioritarioSalida(Schema):
    lugar: int
    cvegeo: str
    municipio: str
    indice: str
    clasificacion: str | None
    visitas: int
    ultima_visita: date | None = Field(description="La más reciente de todo el historial")
    ultima_visita_es_publicacion: bool | None
    dias_desde_ultima: int | None
    deficit_atencion: str | None = Field(description="Puntos que aporta el déficit de atención al índice")


class MunicipioSalida(Schema):
    cvegeo: str
    municipio: str


class FilaCoberturaSalida(Schema):
    lugar: int | None
    cvegeo: str
    municipio: str
    indice: str | None
    clasificacion: str | None
    visitas: int
    visitas_solo_medio_propio: int
    menciones: int
    menciones_por_tipo: dict[str, int] = Field(description="Los 9 tipos de afirmación, sin agrupar")
    temas: dict[str, int]
    documentos: int
    ultima_visita: date | None = Field(description="La más reciente de todo el historial")
    ultima_visita_es_publicacion: bool | None
    dias_desde_ultima: int | None


class CoberturaSalida(Schema):
    aviso: str
    actor: ActorGiraSalida
    actores: list[ActorGiraSalida]
    base: BaseCoberturaActorSalida | None
    prioritarios_n: int
    prioritarios_sin_visita: list[PrioritarioSalida]
    sin_indice: list[MunicipioSalida]
    filas: list[FilaCoberturaSalida]


def _base(b: BaseActor | None) -> BaseCoberturaActorSalida | None:
    if b is None:
        return None
    aviso = None if b.suficiente else (
        f"Base insuficiente: {b.documentos} documentos en el periodo, menos que el mínimo de {b.minimo}. "
        "Con pocos datos casi todos los municipios salen como ignorados."
    )  # fmt: skip
    return BaseCoberturaActorSalida(
        periodo_inicio=b.periodo_inicio,
        periodo_fin=b.periodo_fin,
        documentos=b.documentos,
        minimo=b.minimo,
        suficiente=b.suficiente,
        aviso=aviso,
    )


@router.get(
    "/gira/cobertura",
    response={200: CoberturaSalida, 404: dict[str, str], **SIN_CAMPANA},
    summary="Cobertura de un actor de la campaña contra el índice de prioridad (el candidato por omisión)",
)
def cobertura(
    request: HttpRequest, actor: str | None = Query(None, pattern=r"^[a-z][a-z0-9_]{0,59}$")
) -> CoberturaSalida:
    campana = _campana(request)
    if campana is None:
        raise HttpError(403, "Elige una campaña activa para ver su cobertura")
    try:
        r = consultas.cobertura_contra_prioridad(campana, actor, timezone.localdate())
    except consultas.ActorNoValido as e:
        raise HttpError(404, str(e)) from e
    if r is None:
        raise HttpError(404, "La campaña no tiene candidato")
    nombre = r.nombres
    return CoberturaSalida(
        aviso=consultas.AVISO_GIRA,
        actor=ActorGiraSalida(**r.actor.__dict__),
        actores=[ActorGiraSalida(**a.__dict__) for a in r.actores],
        base=_base(r.base),
        prioritarios_n=r.prioritarios_n,
        prioritarios_sin_visita=[
            PrioritarioSalida(
                lugar=p.lugar,
                cvegeo=p.cvegeo,
                municipio=nombre.get(p.cvegeo, p.cvegeo),
                indice=_texto(p.indice) or "0",
                clasificacion=p.clasificacion,
                visitas=p.visitas,
                ultima_visita=p.ultima_visita_historica,
                ultima_visita_es_publicacion=p.ultima_visita_es_publicacion,
                dias_desde_ultima=p.dias_desde_ultima,
                deficit_atencion=_texto(p.deficit_atencion),
            )
            for p in r.prioritarios_sin_visita
        ],
        sin_indice=[MunicipioSalida(cvegeo=c, municipio=nombre.get(c, c)) for c in r.sin_indice],
        filas=[
            FilaCoberturaSalida(
                lugar=f.lugar,
                cvegeo=f.cvegeo,
                municipio=f.municipio,
                indice=_texto(f.indice),
                clasificacion=f.fila.clasificacion if f.fila else None,
                visitas=f.fila.hechos.visitas if f.fila else 0,
                visitas_solo_medio_propio=f.fila.hechos.visitas_solo_medio_propio if f.fila else 0,
                menciones=f.fila.hechos.menciones if f.fila else 0,
                menciones_por_tipo=_conteo(f.fila.hechos.menciones_por_tipo) if f.fila else {},
                temas=_conteo(f.fila.hechos.temas) if f.fila else {},
                documentos=f.fila.hechos.documentos if f.fila else 0,
                ultima_visita=f.fila.hechos.ultima_visita_historica if f.fila else None,
                ultima_visita_es_publicacion=f.fila.hechos.ultima_visita_es_publicacion if f.fila else None,
                dias_desde_ultima=f.dias_desde_ultima,
            )
            for f in r.filas
        ],
    )


# ------------------------------------------------------------------------------------------------ demanda


class CuentaSalida(Schema):
    clave: str
    nombre: str
    documentos: int
    en_medio_propio: int


class GrupoSalida(CuentaSalida):
    detalle: list[CuentaSalida]


class FilaCruceSalida(Schema):
    cvegeo: str
    municipio: str
    documentos: int
    en_medio_propio: int
    valor: str | None
    desfavorable: bool = Field(description="En el quintil más adverso del estado según el sentido")
    coincide: bool = Field(description="Desfavorable y con el mínimo de documentos (de todos los medios)")


class CruceSalida(Schema):
    tema: str
    tema_nombre: str
    indicador: str
    indicador_nombre: str
    sentido: str
    periodo: str | None
    filas: list[FilaCruceSalida]


class CitaDemandaSalida(Schema):
    texto: str = Field(description="Fragmento anonimizado y verificado contra su párrafo")
    fuente: str = Field(description="Medio, o «Facebook, grupo «X»» en redes")
    fecha: date
    redes: bool


class VozSalida(Schema):
    senales: int
    fuentes: int


class ProblemaSalida(Schema):
    clave: str
    asunto: str
    tema: str
    tema_nombre: str
    municipios: list[MunicipioSalida]
    fuentes: int = Field(description="Medios o grupos distintos (la misma nota cuenta una vez)")
    amplitud: int = Field(description="Municipios × fuentes: el orden")
    senales: int
    quien: dict[str, int] = Field(description="Señales por quién lo plantea (formulada_por)")
    primera: date
    ultima: date
    meses: int = Field(description="Meses distintos con señales en toda la historia")
    persistente: bool = Field(description="En 2 o más meses distintos")
    voces: dict[str, VozSalida] = Field(
        default_factory=dict,
        description="R-17: señales y fuentes de cada voz (gente: ciudadanía y organizaciones; "
        "autoridad_medio: autoridad y medio)",
    )
    sin_voz_ciudadana: bool = Field(
        False, description="Ninguna señal de la ciudadanía ni de organizaciones, en lo recolectado"
    )
    nuevo: bool = Field(description="Su primera señal es de los últimos 30 días")
    cita: CitaDemandaSalida | None


class AsuntoMunicipioSalida(Schema):
    asunto: str
    senales: int
    fuentes: int


class ResumenMunicipioSalida(Schema):
    cvegeo: str
    municipio: str
    senales: int
    fuentes: int
    asuntos: list[AsuntoMunicipioSalida]
    oracion: str = Field(description="Plantilla, no IA")


class MunicipioRedesSalida(Schema):
    cvegeo: str
    municipio: str
    publicaciones: int
    senales: int
    percepciones: int
    grupos: int


class PercepcionSobreSalida(Schema):
    sobre: str
    nombre: str
    tipo: str = Field(description="actor, partido, gobierno, legislativo u otro")
    favorable: int
    desfavorable: int
    mixto: int
    total: int
    asuntos: list[str]


class RedesSalida(Schema):
    nota: str
    senales: int
    percepciones: int
    publicaciones: int
    grupos: int
    problemas: list[ProblemaSalida]
    municipios: list[MunicipioRedesSalida]
    percepcion: list[PercepcionSobreSalida]


class DemandaEstatalSalida(Schema):
    nota: str
    nota_cruce: str
    meses: int = Field(description="0 = todo el historial")
    desde: date | None
    hasta: date
    documentos: int
    en_medio_propio: int
    municipios: int
    minimo_documentos: int
    por_tema: list[GrupoSalida]
    por_municipio: list[GrupoSalida]
    cruce: list[CruceSalida] | None = Field(description="Solo con campaña activa")
    # Rediseño del 3 dic 2026 (por asunto)
    quien: str = Field(
        description="Filtro de quién lo dice: todos, gente, organizaciones o medios_autoridades"
    )
    fuente: str = Field(description="Filtro de fuente: todas, prensa o redes")
    nota_honestidad: str
    senales: int = Field(description="Señales con asunto en el periodo, con los filtros")
    fuentes: int = Field(description="Medios o grupos distintos de esas señales")
    senales_sin_asunto: int = Field(description="Señales capturadas sin asunto: no forman problema")
    problemas: list[ProblemaSalida]
    resumen_municipios: list[ResumenMunicipioSalida]
    sin_cobertura: list[MunicipioSalida] = Field(description="Municipios del estado sin señales (no es 0)")
    redes: RedesSalida | None = Field(description="Nulo con el filtro de fuente «prensa»")


def _grupos(
    grupos: tuple[Grupo, ...], nombres: dict[str, str], nombres_detalle: dict[str, str]
) -> list[GrupoSalida]:
    return [
        GrupoSalida(
            clave=g.clave,
            nombre=nombres.get(g.clave, g.clave),
            documentos=g.documentos,
            en_medio_propio=g.en_medio_propio,
            detalle=[
                CuentaSalida(
                    clave=c.clave,
                    nombre=nombres_detalle.get(c.clave, c.clave),
                    documentos=c.documentos,
                    en_medio_propio=c.en_medio_propio,
                )
                for c in g.detalle
            ],
        )
        for g in grupos
    ]


@router.get(
    "/demanda",
    response={200: DemandaEstatalSalida, 400: dict[str, str]},
    summary="Demanda ciudadana de todo el estado por tema y por municipio, y su cruce con indicadores",
)
def demanda(
    request: HttpRequest,
    meses: int | None = Query(None, description="3, 6 o 12 meses, o 0 = todo; sin él, el de la campaña"),
    quien: str = Query("todos", description="todos, gente, organizaciones o medios_autoridades"),
    fuente: str = Query("todas", description="todas, prensa o redes"),
) -> DemandaEstatalSalida:
    if meses is not None and meses not in consultas.MESES_PERMITIDOS:
        raise HttpError(400, "El periodo de la demanda es de 3, 6 o 12 meses, o 0 para todo")
    if quien not in QUIEN:
        raise HttpError(400, f"«Quién lo dice» es uno de: {', '.join(QUIEN)}")
    if fuente not in FUENTES:
        raise HttpError(400, f"La fuente es una de: {', '.join(FUENTES)}")
    r = consultas.demanda_estatal(
        meses,
        timezone.localdate(),
        _campana(request),
        quien=quien,
        fuente=fuente,
        entidades=tuple(settings.VETA_ENTIDADES),
    )
    mun, tem = r.nombres_municipios, r.nombres_temas

    def problema(p: Problema) -> ProblemaSalida:
        return ProblemaSalida(
            clave=p.clave,
            asunto=p.asunto,
            tema=p.tema,
            tema_nombre=tem.get(p.tema, p.tema),
            municipios=[MunicipioSalida(cvegeo=c, municipio=mun.get(c, c)) for c in p.municipios],
            fuentes=p.fuentes,
            amplitud=p.amplitud,
            senales=p.senales,
            quien=p.quien,
            primera=p.primera,
            ultima=p.ultima,
            meses=p.meses,
            persistente=p.persistente,
            nuevo=p.nuevo,
            cita=None if p.cita is None else CitaDemandaSalida(**p.cita.__dict__),
            voces={k: VozSalida(senales=v[0], fuentes=v[1]) for k, v in p.voces.items()},
            sin_voz_ciudadana=p.sin_voz_ciudadana,
        )

    redes = r.redes
    return DemandaEstatalSalida(
        nota=consultas.NOTA_R10,
        nota_cruce=consultas.NOTA_CRUCE,
        meses=r.meses,
        desde=r.desde,
        hasta=r.hasta,
        documentos=r.demanda.documentos,
        en_medio_propio=r.demanda.en_medio_propio,
        municipios=r.demanda.municipios,
        minimo_documentos=r.minimo_documentos,
        por_tema=_grupos(r.demanda.por_tema, tem, mun),
        por_municipio=_grupos(r.demanda.por_municipio, mun, tem),
        cruce=None
        if r.cruce is None
        else [
            CruceSalida(
                tema=c.indicador.tema,
                tema_nombre=tem.get(c.indicador.tema, c.indicador.tema),
                indicador=c.indicador.indicador,
                indicador_nombre=c.indicador.nombre,
                sentido=c.indicador.sentido,
                periodo=c.indicador.periodo,
                filas=[
                    FilaCruceSalida(
                        cvegeo=f.cvegeo,
                        municipio=mun.get(f.cvegeo, f.cvegeo),
                        documentos=f.documentos,
                        en_medio_propio=f.en_medio_propio,
                        valor=_texto(f.valor),
                        desfavorable=f.desfavorable,
                        coincide=f.coincide,
                    )
                    for f in c.filas
                ],
            )
            for c in r.cruce
        ],
        quien=r.quien,
        fuente=r.fuente,
        nota_honestidad=consultas.NOTA_HONESTIDAD,
        senales=r.senales,
        fuentes=r.fuentes,
        senales_sin_asunto=r.senales_sin_asunto,
        problemas=[problema(p) for p in r.problemas],
        resumen_municipios=[
            ResumenMunicipioSalida(
                cvegeo=m.cvegeo,
                municipio=mun.get(m.cvegeo, m.cvegeo),
                senales=m.senales,
                fuentes=m.fuentes,
                asuntos=[AsuntoMunicipioSalida(asunto=a, senales=s, fuentes=f) for a, s, f in m.asuntos],
                oracion=m.oracion,
            )
            for m in r.resumen
        ],
        sin_cobertura=[MunicipioSalida(cvegeo=c, municipio=n) for c, n in r.sin_cobertura],
        redes=None
        if redes is None
        else RedesSalida(
            nota=consultas.NOTA_REDES,
            senales=redes.senales,
            percepciones=redes.percepciones,
            publicaciones=redes.publicaciones,
            grupos=redes.grupos,
            problemas=[problema(p) for p in redes.problemas],
            municipios=[
                MunicipioRedesSalida(municipio=mun.get(m.cvegeo, m.cvegeo), **m.__dict__)
                for m in redes.municipios
            ],
            percepcion=[
                PercepcionSobreSalida(
                    sobre=x.sobre,
                    nombre=x.nombre,
                    tipo=x.tipo,
                    favorable=x.favorable,
                    desfavorable=x.desfavorable,
                    mixto=x.mixto,
                    total=x.total,
                    asuntos=list(x.asuntos),
                )
                for x in redes.percepcion
            ],
        ),
    )


# ------------------------------------------------------------------------------------------------ redes


class OpcionCitasSalida(Schema):
    clave: str
    nombre: str


class FuenteRedesSalida(Schema):
    clave: str = Field(description="«grupo:<nombre>», «página:<nombre>» o el medio si el título no lo dice")
    clase: str | None = Field(description="grupo, página o nulo si no se identificó")
    nombre: str
    tamano: int | None = Field(description="Miembros o seguidores, del título de su publicación más reciente")
    unidad: str | None = Field(description="miembros o seguidores")
    municipios: list[MunicipioSalida]
    publicaciones: int
    senales: int
    percepciones: int
    citas: int


class CitaRedesSalida(Schema):
    id: str = Field(description="«s-<id>» (señal de demanda) o «p-<id>» (percepción)")
    texto: str = Field(description="Cita verificada contra su párrafo y anonimizada al importar (R5)")
    fuente: str
    fuente_nombre: str
    fuente_clase: str | None
    clase: str = Field(description="queja, peticion, problema_reportado o percepcion")
    tono: str | None = Field(description="Solo en percepción")
    sobre: str | None = Field(description="Solo en percepción: de quién se habla")
    asunto: str
    tema: str
    tema_nombre: str
    cvegeo: str | None = Field(description="Nulo = estatal")
    municipio: str | None
    fecha: date


class LoQueSeComentaSalida(Schema):
    nota: str
    meses: int = Field(description="0 = todo el historial")
    desde: date | None
    hasta: date
    fuentes: list[FuenteRedesSalida] = Field(description="Con los filtros de municipio y tema")
    citas: list[CitaRedesSalida]
    total: int = Field(description="Citas con todos los filtros, incluida la fuente")
    siguiente: str | None = Field(description="Cursor para «despues_de»; nulo si no hay más")
    municipios: list[OpcionCitasSalida] = Field(description="Opciones del filtro: municipios con citas")
    temas: list[OpcionCitasSalida] = Field(description="Opciones del filtro: temas con citas")


@router.get(
    "/demanda/redes",
    response={200: LoQueSeComentaSalida, 400: dict[str, str]},
    summary="Lo que se comenta en redes: citas verificadas por grupo o página, de la más reciente",
)
def demanda_redes(
    request: HttpRequest,
    meses: int | None = Query(None, description="3, 6 o 12 meses, o 0 = todo; sin él, el de la campaña"),
    quien: str = Query("todos", description="todos, gente, organizaciones o medios_autoridades"),
    fuente: str | None = Query(None, description="Clave de un grupo o una página (de `fuentes`)"),
    municipio: str | None = Query(None, description="Clave INEGI del municipio"),
    tema: str | None = Query(None, description="Clave del tema"),
    limite: int = Query(CITAS_POR_PAGINA, ge=1, le=CITAS_POR_PAGINA_MAXIMO),
    despues_de: str | None = Query(None, description="El `siguiente` de la página anterior"),
) -> LoQueSeComentaSalida:
    if meses is not None and meses not in consultas.MESES_PERMITIDOS:
        raise HttpError(400, "El periodo es de 3, 6 o 12 meses, o 0 para todo")
    if quien not in QUIEN:
        raise HttpError(400, f"«Quién lo dice» es uno de: {', '.join(QUIEN)}")
    try:
        r = consultas.lo_que_se_comenta(
            meses,
            timezone.localdate(),
            _campana(request),
            quien=quien,
            fuente=fuente,
            municipio=municipio,
            tema=tema,
            limite=limite,
            despues_de=despues_de,
        )
    except ValueError as error:
        raise HttpError(400, str(error)) from error
    mun, tem = r.nombres_municipios, r.nombres_temas
    return LoQueSeComentaSalida(
        nota=consultas.NOTA_REDES,
        meses=r.meses,
        desde=r.desde,
        hasta=r.hasta,
        fuentes=[
            FuenteRedesSalida(
                clave=f.clave,
                clase=f.clase,
                nombre=f.nombre,
                tamano=f.tamano,
                unidad=f.unidad,
                municipios=[MunicipioSalida(cvegeo=c, municipio=mun.get(c, c)) for c in f.municipios],
                publicaciones=f.publicaciones,
                senales=f.senales,
                percepciones=f.percepciones,
                citas=f.citas,
            )
            for f in r.fuentes
        ],
        citas=[
            CitaRedesSalida(
                id=c.id,
                texto=c.texto,
                fuente=c.fuente,
                fuente_nombre=c.fuente_nombre,
                fuente_clase=c.fuente_clase,
                clase=c.clase,
                tono=c.tono,
                sobre=c.sobre,
                asunto=c.asunto,
                tema=c.tema,
                tema_nombre=tem.get(c.tema, c.tema),
                cvegeo=c.cvegeo,
                municipio=mun.get(c.cvegeo, c.cvegeo) if c.cvegeo else None,
                fecha=c.fecha,
            )
            for c in r.pagina.citas
        ],
        total=r.pagina.total,
        siguiente=r.pagina.siguiente,
        municipios=[OpcionCitasSalida(clave=c, nombre=mun.get(c, c)) for c in r.municipios],
        temas=[OpcionCitasSalida(clave=t, nombre=tem.get(t, t)) for t in r.temas],
    )
