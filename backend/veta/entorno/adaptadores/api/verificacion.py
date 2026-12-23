"""Rutas de entorno para encuestas, tendencia, trayectoria y consistencia (E8, sesión 2; UI-08 y UI-09).

Exigen sesión con segundo factor (lo pone la API). Las encuestas son de terceros: VETA las registra y las
analiza, no hace encuestas propias (R10). La ficha muestra hechos y avisos; no califica la confiabilidad.
Donde la casa no publicó margen, el punto lo dice (`margen` nulo): no se inventa. Las cifras muestran su
cotejo con el valor oficial, su fuente y su fecha, o el motivo por el que no hay comparación (R11).
"""

from datetime import date
from decimal import Decimal
from typing import Any

from django.http import HttpRequest
from ninja import Path, Query, Router, Schema
from ninja.errors import HttpError

from veta.entorno.adaptadores import semillas
from veta.entorno.aplicacion import consultas_verificacion as consultas
from veta.entorno.dominio import temas_trayectoria as tt
from veta.entorno.dominio.encuestas import AVISOS, MOTIVOS_NO_COMPARABLE
from veta.plataforma.aplicacion import catalogo_actores
from veta.territorial.aplicacion import valores_oficiales

from ..orm.lector_verificacion import LectorVerificacionOrm
from .conversacion import CitaSalida, citas_salida

router = Router(tags=["entorno"])
_CLAVE = r"^[a-z][a-z0-9_]{0,59}$"


class AvisoEncuestaSalida(Schema):
    clave: str
    texto: str


class ResultadoEncuestaSalida(Schema):
    escenario: str
    actor: str
    metrica: str
    valor: Decimal
    pagina: int | None = None
    nota: str = ""
    postulado_por: str | None = None  # partido o coalición con que la encuesta plantea al candidato


class FichaEncuestaSalida(Schema):
    encuesta_id: str
    casa: str
    cliente: str | None
    levantamiento_inicio: date | None
    levantamiento_fin: date | None
    fecha_publicacion: date | None
    fecha_serie: date | None
    tipo_fecha: str
    muestra: int | None
    metodo: str | None
    margen_error: Decimal | None
    registrada_ante: str
    metodologia_publica: bool
    coincide_medio: str
    medio: str | None
    medio_propio: bool
    url_nota: str | None
    fuente_primaria_url: str | None
    notas: str
    avisos: list[AvisoEncuestaSalida]
    fuera_de_tendencia: list[ResultadoEncuestaSalida]
    resultados: list[ResultadoEncuestaSalida]  # todos (también los de la tendencia)
    origen: str  # veta (se corrige y se retira en VETA) o paquete (solo se anota)
    doc_id: str | None
    registro_evidencia: str
    estudio: str | None  # nombre del estudio en PDF adjunto


class PuntoTendenciaSalida(Schema):
    encuesta_id: str
    casa: str  # la línea une solo puntos de la misma casa
    fecha: date
    tipo_fecha: str
    valor: Decimal
    origen: str
    margen: Decimal | None
    inferior: Decimal | None
    superior: Decimal | None


class SerieTendenciaSalida(Schema):
    grupo: str
    escenario: str
    escenario_nombre: str
    metrica: str
    actor: str
    actor_nombre: str
    puntos: list[PuntoTendenciaSalida]


class CandidatoPartidoSalida(Schema):
    encuesta_id: str
    escenario: str
    candidato: str
    metrica: str
    valor_candidato: Decimal
    partido: str
    escenario_partido: str
    valor_partido: Decimal
    diferencia: Decimal
    contra: str  # postulacion (la encuesta dice quién lo postula) o partido (no lo dice: su partido)
    margen: Decimal | None
    supera_margen: bool | None  # None: sin margen publicado (no cuenta)


class NoComparableSalida(Schema):
    encuesta_id: str
    escenario: str  # vacío: la encuesta entera
    candidato: str
    partido: str
    contra: str
    motivo: str
    texto: str


class TendenciaSalida(Schema):
    series: list[SerieTendenciaSalida]
    candidato_contra_partido: list[CandidatoPartidoSalida]
    candidato_partido_no_comparables: list[NoComparableSalida]
    sin_fecha: list[str]


class RegistroTrayectoriaSalida(Schema):
    registro_id: str
    fecha: date
    tipo: str
    descripcion: str
    autoria: str | None
    resultado: str | None
    sentido_voto: str | None
    fuente_oficial_url: str | None
    estado_verificacion: str
    temas: list[str]
    tema_palabras: str  # asignado por las palabras del título (semilla editable) o sin_tema
    # Contrato 1.4
    fecha_precision: str  # dia, mes o anio
    temas_fuente: list[str]  # el tema según la fuente oficial (p. ej. el SIL)
    tema: str  # por lo que se agrupa: la etiqueta de la fuente, o el tema por palabras, o «Sin tema»
    tema_origen: str  # fuente, palabras o sin_tema
    temas_catalogo: list[str]  # claves del catálogo del discurso (para cruzar con lo que dice el actor)


class TrayectoriaSalida(Schema):
    actor: str
    nombre: str
    por_tipo: dict[str, int]
    por_autoria: dict[str, int]
    por_tema: dict[str, int]
    por_tema_palabras: dict[str, int]
    nombres_temas: dict[str, str]
    registros: list[RegistroTrayectoriaSalida]


class ValorOficialSalida(Schema):
    indicador: str
    indicador_nombre: str
    territorio: str
    periodo: str
    inicio: date
    fin: date
    valor: Decimal
    metodologia: str
    fuente: str
    conjunto: str
    fecha_corte: date | None
    fecha_publicacion: date | None


class CifraCotejadaSalida(Schema):
    cifra_id: str
    afirmacion_id: str
    doc_id: str
    fecha_cita: date
    url: str
    medio_propio: bool
    indicador_texto: str
    valor: Decimal
    valor_maximo: Decimal | None
    unidad: str
    periodo_referido: str | None
    periodo_inicio: date | None
    periodo_fin: date | None
    estado: str
    estado_origen: str
    motivo: str | None
    indicador: str | None
    valor_oficial: Decimal | None
    fuente_oficial: str | None
    marcas: list[str]
    diferencia_relativa: Decimal | None
    inconsistente_con: list[str]
    estado_calculado: str | None
    valores_oficiales: list[ValorOficialSalida]


class ConsistenciaSalida(Schema):
    actor: str
    nombre: str
    por_estado: dict[str, int]
    cifras: list[CifraCotejadaSalida]
    # afirmación → lo que dijo, con su medio, fecha y liga al párrafo o al minuto (UI-08, verificador)
    citas: dict[str, CitaSalida]


def _encuesta(f: consultas.FichaConAvisos) -> FichaEncuestaSalida:
    x, fi = f.encuesta, f.encuesta.ficha
    return FichaEncuestaSalida(
        encuesta_id=fi.clave,
        casa=fi.casa,
        cliente=fi.cliente,
        levantamiento_inicio=fi.levantamiento_inicio,
        levantamiento_fin=fi.levantamiento_fin,
        fecha_publicacion=fi.fecha_publicacion,
        fecha_serie=f.fecha_serie,
        tipo_fecha=f.tipo_fecha,
        muestra=fi.muestra,
        metodo=fi.metodo,
        margen_error=fi.margen_error,
        registrada_ante=fi.registrada_ante,
        metodologia_publica=fi.metodologia_publica,
        coincide_medio=fi.coincide_medio,
        medio=x.medio,
        medio_propio=fi.medio_propio,
        url_nota=x.url_nota,
        fuente_primaria_url=x.fuente_primaria_url,
        notas=x.notas,
        avisos=[AvisoEncuestaSalida(clave=a, texto=AVISOS[a]) for a in f.avisos],
        fuera_de_tendencia=[
            ResultadoEncuestaSalida(escenario=r.escenario, actor=r.actor, metrica=r.metrica, valor=r.valor)
            for r in f.fuera_de_tendencia
        ],
        resultados=[
            ResultadoEncuestaSalida(
                escenario=r.escenario,
                actor=r.actor,
                metrica=r.metrica,
                valor=r.valor,
                pagina=r.pagina,
                nota=r.nota,
                postulado_por=(f.postulaciones or {}).get((r.escenario, r.actor)),
            )
            for r in f.resultados
        ],
        origen=x.origen,
        doc_id=x.doc_id,
        registro_evidencia=x.registro_evidencia,
        estudio=x.estudio,
    )


def _cifra(c: consultas.CifraConFuente) -> CifraCotejadaSalida:
    x, rastro = c.cifra, c.cifra.cotejo
    diferencia: Any = rastro.get("diferencia_relativa")
    return CifraCotejadaSalida(
        cifra_id=x.cifra_id,
        afirmacion_id=x.afirmacion_id,
        doc_id=x.doc_id,
        fecha_cita=x.fecha_cita,
        url=x.url,
        medio_propio=x.medio_propio,
        indicador_texto=x.indicador_texto,
        valor=x.valor,
        valor_maximo=x.valor_maximo,
        unidad=x.unidad,
        periodo_referido=x.periodo_referido,
        periodo_inicio=x.periodo_inicio,
        periodo_fin=x.periodo_fin,
        estado=x.estado,
        estado_origen=x.estado_origen,
        motivo=x.motivo,
        indicador=x.indicador,
        valor_oficial=x.valor_oficial,
        fuente_oficial=x.fuente_oficial,
        marcas=list(rastro.get("marcas", [])),
        diferencia_relativa=Decimal(diferencia) if diferencia is not None else None,
        inconsistente_con=list(rastro.get("inconsistente_con", [])),
        estado_calculado=rastro.get("estado_calculado"),
        valores_oficiales=[
            ValorOficialSalida(
                indicador=v.indicador,
                indicador_nombre=v.indicador_nombre,
                territorio=v.territorio,
                periodo=v.etiqueta,
                inicio=v.inicio,
                fin=v.fin,
                valor=v.valor,
                metodologia=v.metodologia,
                fuente=v.fuente,
                conjunto=v.conjunto,
                fecha_corte=v.fecha_corte,
                fecha_publicacion=v.fecha_publicacion,
            )
            for v in c.valores
        ],
    )


@router.get(
    "/encuestas", response=list[FichaEncuestaSalida], summary="Encuestas publicadas con su ficha y avisos"
)
def encuestas(request: HttpRequest) -> list[FichaEncuestaSalida]:
    return [_encuesta(f) for f in consultas.fichas(LectorVerificacionOrm())]


@router.get(
    "/encuestas/tendencia",
    response=TendenciaSalida,
    summary="Tendencia por escenario (sin mezclarlos), banda de margen y candidato contra quien lo postula",
)
def tendencia(
    request: HttpRequest, grupo: str | None = Query(None, pattern="^(candidato|partido|opinion)$")
) -> TendenciaSalida:
    t = consultas.tendencia(LectorVerificacionOrm(), catalogo_actores.militancia_de, grupo)
    return TendenciaSalida(
        series=[
            SerieTendenciaSalida(
                grupo=s.grupo,
                escenario=s.escenario,
                escenario_nombre=s.escenario_nombre,
                metrica=s.metrica,
                actor=s.actor,
                actor_nombre=s.actor_nombre,
                puntos=[
                    PuntoTendenciaSalida(
                        encuesta_id=p.encuesta,
                        casa=(t.casas or {}).get(p.encuesta, ""),
                        fecha=p.fecha,
                        tipo_fecha=p.tipo_fecha,
                        valor=p.valor,
                        origen=p.origen,
                        margen=p.margen,
                        inferior=p.inferior,
                        superior=p.superior,
                    )
                    for p in s.puntos
                    if p.fecha is not None
                ],
            )
            for s in t.series
        ],
        candidato_contra_partido=[
            CandidatoPartidoSalida(
                encuesta_id=d.encuesta,
                escenario=d.escenario,
                candidato=d.candidato,
                metrica=d.metrica,
                valor_candidato=d.valor_candidato,
                partido=d.partido,
                escenario_partido=d.escenario_partido,
                valor_partido=d.valor_partido,
                diferencia=d.diferencia,
                contra=d.contra,
                margen=d.margen,
                supera_margen=d.supera_margen,
            )
            for d in t.diferencias
        ],
        candidato_partido_no_comparables=[
            NoComparableSalida(
                encuesta_id=n.encuesta,
                escenario=n.escenario,
                candidato=n.candidato,
                partido=n.partido,
                contra=n.contra,
                motivo=n.motivo,
                texto=MOTIVOS_NO_COMPARABLE[n.motivo],
            )
            for n in t.no_comparables
        ],
        sin_fecha=list(t.sin_fecha),
    )


_SIN_TEMA = tt.TemaAsignado("Sin tema", tt.SIN_TEMA, ())


@router.get(
    "/trayectoria/{actor}",
    response=TrayectoriaSalida,
    summary="Trayectoria pública de un actor: registros con su autoría y la lista de votos",
)
def trayectoria(request: HttpRequest, actor: str = Path(..., pattern=_CLAVE)) -> TrayectoriaSalida:
    try:
        t = consultas.trayectoria(
            LectorVerificacionOrm(),
            actor,
            semillas.reglas_temas_trayectoria(),
            semillas.equivalencias_temas_fuente(),
        )
    except consultas.ActorDesconocido as error:
        raise HttpError(404, "Actor fuera del catálogo") from error
    return TrayectoriaSalida(
        actor=t.actor,
        nombre=t.nombre,
        por_tipo=t.por_tipo,
        por_autoria=t.por_autoria,
        por_tema=t.por_tema,
        por_tema_palabras=t.por_tema_palabras or {},
        nombres_temas=t.nombres_temas or {},
        registros=[
            RegistroTrayectoriaSalida(
                registro_id=r.registro_id,
                fecha=r.fecha,
                tipo=r.tipo,
                descripcion=r.descripcion,
                autoria=r.autoria,
                resultado=r.resultado,
                sentido_voto=r.sentido_voto,
                fuente_oficial_url=r.fuente_oficial_url,
                estado_verificacion=r.estado_verificacion,
                temas=list(r.temas),
                tema_palabras=(t.tema_palabras or {}).get(r.registro_id, "sin_tema"),
                fecha_precision=r.fecha_precision,
                temas_fuente=list(r.temas_fuente),
                tema=(a := (t.tema_asignado or {}).get(r.registro_id, _SIN_TEMA)).nombre,
                tema_origen=a.origen,
                temas_catalogo=list(a.catalogo),
            )
            for r in t.registros
        ],
    )


@router.get(
    "/consistencia/{actor}",
    response=ConsistenciaSalida,
    summary="Cifras citadas por un actor con su cotejo contra el valor oficial, su fuente y su fecha",
)
def consistencia(request: HttpRequest, actor: str = Path(..., pattern=_CLAVE)) -> ConsistenciaSalida:
    try:
        c = consultas.consistencia(LectorVerificacionOrm(), actor, valores_oficiales.valores_por_id)
    except consultas.ActorDesconocido as error:
        raise HttpError(404, "Actor fuera del catálogo") from error
    return ConsistenciaSalida(
        actor=c.actor,
        nombre=c.nombre,
        por_estado=c.por_estado,
        cifras=[_cifra(x) for x in c.cifras],
        citas=citas_salida([x.cifra.afirmacion_id for x in c.cifras]),
    )
