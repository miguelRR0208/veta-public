"""Rutas de la captura por fragmento (UI-11 en la SPA, decisión del 9 nov 2026) y de la demanda ciudadana de
la ficha (UI-04). E10, sesión 2.

Exige sesión con segundo factor (lo pone la API). Todo es público: los hechos no dependen de la campaña. La
captura es humana (R7): el operador elige de listas cerradas. Los fragmentos ya vienen anonimizados (ADR-033)
y las marcas del detector son posiciones, nunca nombres; el original de bronce no sale por aquí. La demanda es
señal de quien publica, no encuesta (R10, R11), con su base de documentos y de medio propio (R8).
"""

import logging
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from ninja import Field, Path, Query, Router, Schema
from ninja.errors import HttpError

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.recoleccion import LecturaManual, RecoleccionCampana
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.tareas.recoleccion import FUNCION_CORRER
from veta.entorno.aplicacion import captura as casos
from veta.entorno.aplicacion import demanda as consultas_demanda
from veta.entorno.dominio import programacion
from veta.entorno.dominio.captura import (
    LARGO_ASUNTO,
    LARGO_CITA,
    EntradaAfirmacion,
    EntradaCifra,
    EntradaPercepcion,
    EntradaSenal,
    Marca,
)
from veta.entorno.puertos.captura import (
    AfirmacionCapturada,
    DocumentoEnLote,
    LoteResumen,
    Opcion,
    PercepcionCapturada,
    SenalesMunicipio,
)

router = Router(tags=["captura"])
registro = logging.getLogger(__name__)

LOTE = Path(..., pattern=r"^[a-z]+-\d{4}-\d{4}$")
DOC = Path(..., min_length=1, max_length=200)
# Capturada a mano (`<lote>-<nnn>`) o importada de una extracción por archivo (`<lote>.a<nnn>`, C-61).
AFIRMACION = Path(..., pattern=r"^[a-z]+-\d{4}-\d{4}(-\d{3,}|\.a\d{3,})$")


class ErrorCapturaSalida(Schema):
    detail: str
    errores: list[str] = []


ERRORES = {404: ErrorCapturaSalida, 409: ErrorCapturaSalida, 422: ErrorCapturaSalida}

# ---------------------------------------------------------------------------------------------- esquemas


class OpcionCapturaSalida(Schema):
    clave: str
    nombre: str
    grupo: str | None


class MunicipioCapturaSalida(Schema):
    cvegeo: str
    nombre: str


class OpcionesCapturaSalida(Schema):
    actores: list[OpcionCapturaSalida]
    temas: list[OpcionCapturaSalida]
    blancos: list[OpcionCapturaSalida]
    formas: list[OpcionCapturaSalida]
    tipos: list[OpcionCapturaSalida]
    concreciones: list[OpcionCapturaSalida]
    confianzas: list[OpcionCapturaSalida]
    tipos_senal: list[OpcionCapturaSalida]
    formulada_por: list[OpcionCapturaSalida]
    municipios: list[MunicipioCapturaSalida]
    sectores: list[OpcionCapturaSalida]
    asuntos: list[OpcionCapturaSalida] = Field(
        default_factory=list, description="Asuntos ya usados (clave = nombre; grupo = tema) para sugerirlos"
    )
    tonos_percepcion: list[OpcionCapturaSalida] = Field(default_factory=list)
    quien_percepcion: list[OpcionCapturaSalida] = Field(default_factory=list)
    umbral_cita: float


class LoteCapturaSalida(Schema):
    lote_id: str
    tipo: str
    estado: str
    palabras: int
    documentos: int
    pendientes: int
    afirmaciones: int
    senales: int
    creado_en: date


class LotesArmadosSalida(Schema):
    lotes: list[str]
    avisos: list[str]


class FragmentoCapturaSalida(Schema):
    localizador: str
    texto: str
    dudoso: bool


class MarcaNombreSalida(Schema):
    localizador: str
    inicio: int
    fin: int


class AfirmacionCapturadaSalida(Schema):
    afirmacion_id: str
    actor: str
    localizador: str
    forma: str
    texto: str
    tema: str
    tipo: str
    concrecion: str
    estado_verificacion: str
    coincidencia: float | None
    municipios: list[str]
    blancos: list[str]
    mencionados: list[str]
    propuestos: list[list[str]] = Field(description="Pares [campo, valor] fuera de catálogo (RF-G-05)")
    cifras: int = Field(description="Cifras citadas (por verificar) que lleva")
    avisos: list[str]
    sectores: list[str] = Field(default_factory=list, description="Sectores a los que se dirige")


class SenalCapturadaSalida(Schema):
    senal_id: int
    tipo: str
    tema: str
    cvegeo: str
    formulada_por: str
    localizador: str | None
    asunto: str = ""


class PercepcionCapturadaSalida(Schema):
    percepcion_id: int
    localizador: str | None
    cvegeo: str | None = Field(description="Municipio; vacío = estatal")
    sobre: str
    tono: str
    quien: str
    tema: str
    asunto: str
    cita: str
    cita_coincide: bool


class DocumentoCapturaSalida(Schema):
    doc_id: str
    orden: int
    estado: str
    solo_titular: bool
    tipo: str
    titulo: str
    fecha: date = Field(description="Fecha de publicación (R11)")
    fecha_dudosa: bool
    url: str
    medio: str
    medio_propio: bool
    palabras: int
    fragmentos: list[FragmentoCapturaSalida]
    marcas: list[MarcaNombreSalida]
    afirmaciones: list[AfirmacionCapturadaSalida]
    senales: list[SenalCapturadaSalida]
    percepciones: list[PercepcionCapturadaSalida] = Field(default_factory=list)


class LoteCapturaDetalleSalida(Schema):
    lote: LoteCapturaSalida
    documentos: list[DocumentoCapturaSalida]


class AfirmacionGuardadaSalida(Schema):
    afirmacion: AfirmacionCapturadaSalida
    documento: DocumentoCapturaSalida


class CifraEntrada(Schema):
    indicador: str = Field(max_length=300)
    valor: Decimal
    valor_maximo: Decimal | None = None
    unidad: str = Field(max_length=60)
    periodo: str = Field("", max_length=60)


class AfirmacionCapturaEntrada(Schema):
    actor: str = Field(max_length=80)
    localizador: str = Field(max_length=20)
    forma: str = Field(max_length=40)
    texto: str = Field(max_length=4000)
    tema: str = Field(max_length=120)
    subtema: str = Field("", max_length=200)
    tipo: str = Field(max_length=40)
    concrecion: str = Field(max_length=40)
    hablante_confianza: str | None = Field(None, max_length=10)
    municipios: list[str] = Field(default_factory=list, max_length=58)
    actores_mencionados: list[str] = Field(default_factory=list, max_length=30)
    blancos: list[str] = Field(default_factory=list, max_length=20)
    datos_citados: str = Field("", max_length=2000)
    notas: str = Field("", max_length=2000)
    cifras: list[CifraEntrada] = Field(default_factory=list, max_length=10)
    sectores: list[str] = Field(default_factory=list, max_length=20)


class SenalCapturaEntrada(Schema):
    tipo: str = Field(max_length=40)
    tema: str = Field(max_length=120)
    municipios: list[str] = Field(max_length=58)
    formulada_por: str = Field("no_se_sabe", max_length=40)
    localizador: str | None = Field(None, max_length=20)
    asunto: str = Field(max_length=LARGO_ASUNTO, description="De qué se queja la gente, sin nombres")


class PercepcionCapturaEntrada(Schema):
    localizador: str = Field(max_length=20)
    municipio: str | None = Field(None, max_length=5, description="Vacío = estatal")
    sobre: str = Field(max_length=80, description="Actor del catálogo o blanco (gobierno, partido)")
    tono: str = Field(max_length=20)
    quien: str = Field(max_length=20)
    tema: str = Field(max_length=120)
    asunto: str = Field(max_length=LARGO_ASUNTO)
    cita: str = Field(max_length=LARGO_CITA)


class PercepcionGuardadaSalida(Schema):
    percepcion_id: int
    avisos: list[str]
    documento: DocumentoCapturaSalida


class EstadoDocumentoEntrada(Schema):
    estado: Literal["pendiente", "sin_afirmaciones"]


class MarcaNombreEntrada(Schema):
    localizador: str = Field(max_length=20)
    inicio: int = Field(ge=0)
    fin: int = Field(ge=0)
    decision: Literal["persona", "publico", "no_nombre"]


class TemaDemandaSalida(Schema):
    clave: str
    descripcion: str
    ambito: str | None
    documentos: int
    en_medio_propio: int
    por_tipo: list[list[Any]] = Field(description="Pares [tipo de señal, documentos]")


class MesDemandaSalida(Schema):
    mes: str
    documentos: int
    en_medio_propio: int


class SenalRecienteSalida(Schema):
    senal_id: int
    tipo: str
    tema: str
    tema_descripcion: str
    formulada_por: str
    fecha: date = Field(description="Fecha de publicación de la nota (R11)")
    doc_id: str
    titulo: str
    medio: str
    medio_propio: bool
    localizador: str | None


class DemandaSalida(Schema):
    cvegeo: str
    meses: int
    desde: date | None
    senales: int
    documentos: int
    en_medio_propio: int
    primera_fecha: date | None
    ultima_fecha: date | None
    temas: list[TemaDemandaSalida]
    por_mes: list[MesDemandaSalida]
    recientes: list[SenalRecienteSalida]


# ---------------------------------------------------------------------------------------------- conversión


def _opciones(xs: tuple[Opcion, ...]) -> list[OpcionCapturaSalida]:
    return [OpcionCapturaSalida(clave=o.clave, nombre=o.nombre, grupo=o.grupo) for o in xs]


def _lote(r: LoteResumen) -> LoteCapturaSalida:
    return LoteCapturaSalida(**r.__dict__)


def _afirmacion(a: AfirmacionCapturada, umbral: Decimal) -> AfirmacionCapturadaSalida:
    return AfirmacionCapturadaSalida(
        afirmacion_id=a.afirmacion_id,
        actor=a.actor,
        localizador=a.localizador,
        forma=a.forma,
        texto=a.texto,
        tema=a.tema,
        tipo=a.tipo,
        concrecion=a.concrecion,
        estado_verificacion=a.estado_verificacion,
        coincidencia=None if a.coincidencia is None else float(a.coincidencia),
        municipios=list(a.municipios),
        blancos=list(a.blancos),
        mencionados=list(a.mencionados),
        propuestos=[list(p) for p in a.propuestos],
        cifras=a.cifras,
        avisos=casos.avisos_de(a, umbral),
        sectores=list(a.sectores),
    )


def _percepcion(p: PercepcionCapturada) -> PercepcionCapturadaSalida:
    return PercepcionCapturadaSalida(**p.__dict__)


def _documento(d: DocumentoEnLote, umbral: Decimal) -> DocumentoCapturaSalida:
    return DocumentoCapturaSalida(
        doc_id=d.doc_id,
        orden=d.orden,
        estado=d.estado,
        solo_titular=d.solo_titular,
        tipo=d.tipo,
        titulo=d.titulo,
        fecha=d.fecha,
        fecha_dudosa=d.fecha_dudosa,
        url=d.url,
        medio=d.medio,
        medio_propio=d.medio_propio,
        palabras=d.palabras,
        fragmentos=[
            FragmentoCapturaSalida(localizador=f.localizador, texto=f.texto, dudoso=f.dudoso)
            for f in d.fragmentos
        ],
        marcas=[MarcaNombreSalida(localizador=m.localizador, inicio=m.inicio, fin=m.fin) for m in d.marcas],
        afirmaciones=[_afirmacion(a, umbral) for a in d.afirmaciones],
        senales=[
            SenalCapturadaSalida(
                senal_id=s.senal_id,
                tipo=s.tipo,
                tema=s.tema,
                cvegeo=s.cvegeo,
                formulada_por=s.formulada_por,
                localizador=s.localizador,
                asunto=s.asunto,
            )
            for s in d.senales
        ],
        percepciones=[_percepcion(p) for p in d.percepciones],
    )


def _umbral() -> Decimal:
    return Decimal(str(semillas.parametros().umbral_cita))


def _usuario(request: HttpRequest) -> int | None:
    return getattr(request.user, "pk", None)


def _ejecutar[T](hacer: Callable[[], T]) -> T | tuple[int, ErrorCapturaSalida]:
    """Corre el caso de uso en una transacción (lo guardado y su evento, juntos) y traduce sus errores."""
    try:
        with transaction.atomic():
            return hacer()
    except casos.CapturaInvalida as e:
        return 422, ErrorCapturaSalida(detail="Revisa lo capturado", errores=list(e.errores))
    except casos.NoEncontrado as e:
        return 404, ErrorCapturaSalida(detail=str(e))
    except casos.EstadoNoPermitido as e:
        return 409, ErrorCapturaSalida(detail=str(e))


def _documento_actual(repo: RepositorioCapturaOrm, lote_id: str, doc_id: str) -> DocumentoCapturaSalida:
    d = repo.documento(lote_id, doc_id)
    if d is None:
        raise casos.NoEncontrado(f"El documento «{doc_id}» no está en el lote «{lote_id}»")
    return _documento(d, _umbral())


# ---------------------------------------------------------------------------------------------- rutas


@router.get(
    "/captura/opciones", response=OpcionesCapturaSalida, summary="Listas cerradas del formulario de captura"
)
def opciones(request: HttpRequest) -> OpcionesCapturaSalida:
    o = casos.opciones_formulario(RepositorioCapturaOrm(), semillas.parametros())
    return OpcionesCapturaSalida(
        actores=[OpcionCapturaSalida(clave=c, nombre=n, grupo=t) for c, n, t in o.actores],
        temas=_opciones(o.opciones.temas),
        blancos=_opciones(o.opciones.blancos),
        formas=_opciones(o.opciones.formas),
        tipos=_opciones(o.opciones.tipos),
        concreciones=_opciones(o.opciones.concreciones),
        confianzas=_opciones(o.opciones.confianzas),
        tipos_senal=_opciones(o.opciones.tipos_senal),
        formulada_por=_opciones(o.opciones.formulada_por),
        municipios=[MunicipioCapturaSalida(cvegeo=c, nombre=n) for c, n in o.municipios],
        sectores=_opciones(o.opciones.sectores),
        asuntos=_opciones(o.opciones.asuntos),
        tonos_percepcion=_opciones(o.opciones.tonos_percepcion),
        quien_percepcion=_opciones(o.opciones.quien_percepcion),
        umbral_cita=float(o.umbral_cita),
    )


@router.get("/captura/lotes", response=list[LoteCapturaSalida], summary="Lotes de captura con su avance")
def lotes(request: HttpRequest) -> list[LoteCapturaSalida]:
    return [_lote(r) for r in casos.listar_lotes(RepositorioCapturaOrm())]


@router.post(
    "/captura/lotes/armar",
    response=LotesArmadosSalida,
    summary="Arma lotes con lo nuevo (sin repetir lo leído)",
)
def armar(request: HttpRequest) -> LotesArmadosSalida:
    with transaction.atomic():
        creados, avisos = casos.armar_lotes(
            RepositorioCapturaOrm(),
            semillas.parametros(),
            hoy=timezone.localdate(),
            usuario_id=_usuario(request),
        )
    return LotesArmadosSalida(lotes=creados, avisos=avisos)


@router.get(
    "/captura/lotes/{lote_id}",
    response={200: LoteCapturaDetalleSalida, **ERRORES},
    summary="Un lote con sus documentos",
)
def lote(request: HttpRequest, lote_id: str = LOTE) -> Any:
    def hacer() -> LoteCapturaDetalleSalida:
        d = casos.leer_lote(RepositorioCapturaOrm(), lote_id)
        umbral = _umbral()
        return LoteCapturaDetalleSalida(
            lote=_lote(d.resumen), documentos=[_documento(x, umbral) for x in d.documentos]
        )

    return _ejecutar(hacer)


@router.post(
    "/captura/lotes/{lote_id}/documentos/{doc_id}/afirmaciones",
    response={200: AfirmacionGuardadaSalida, **ERRORES},
    summary="Guarda una afirmación del fragmento (valida la cita y propone lo que está fuera de catálogo)",
)
def guardar_afirmacion(
    request: HttpRequest, datos: AfirmacionCapturaEntrada, lote_id: str = LOTE, doc_id: str = DOC
) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> AfirmacionGuardadaSalida:
        entrada = EntradaAfirmacion(
            actor=datos.actor,
            localizador=datos.localizador,
            forma=datos.forma,
            texto=datos.texto,
            tema=datos.tema,
            subtema=datos.subtema,
            tipo=datos.tipo,
            concrecion=datos.concrecion,
            hablante_confianza=datos.hablante_confianza,
            municipios=tuple(datos.municipios),
            actores_mencionados=tuple(datos.actores_mencionados),
            blancos=tuple(datos.blancos),
            sectores=tuple(datos.sectores),
            datos_citados=datos.datos_citados,
            notas=datos.notas,
            cifras=tuple(
                EntradaCifra(c.indicador, c.valor, c.valor_maximo, c.unidad, c.periodo) for c in datos.cifras
            ),
        )
        a = casos.guardar_afirmacion(
            repo, semillas.parametros(), lote_id, doc_id, entrada, usuario_id=_usuario(request)
        )
        return AfirmacionGuardadaSalida(
            afirmacion=_afirmacion(a, _umbral()), documento=_documento_actual(repo, lote_id, doc_id)
        )

    return _ejecutar(hacer)


@router.post(
    "/captura/afirmaciones/{afirmacion_id}/quitar",
    response={200: DocumentoCapturaSalida, **ERRORES},
    summary="Quita una afirmación de un lote abierto (su id no se reutiliza)",
)
def quitar_afirmacion(request: HttpRequest, afirmacion_id: str = AFIRMACION) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> DocumentoCapturaSalida:
        casos.quitar_afirmacion(repo, afirmacion_id, usuario_id=_usuario(request))
        lote_id, doc_id, _ = repo.afirmacion_de_lote(afirmacion_id) or ("", "", False)
        return _documento_actual(repo, lote_id, doc_id)

    return _ejecutar(hacer)


@router.post(
    "/captura/lotes/{lote_id}/documentos/{doc_id}/senales",
    response={200: DocumentoCapturaSalida, **ERRORES},
    summary="Marca una señal ciudadana (queja, petición o problema reportado); una fila por municipio",
)
def guardar_senal(
    request: HttpRequest, datos: SenalCapturaEntrada, lote_id: str = LOTE, doc_id: str = DOC
) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> DocumentoCapturaSalida:
        entrada = EntradaSenal(
            tipo=datos.tipo,
            tema=datos.tema,
            municipios=tuple(datos.municipios),
            formulada_por=datos.formulada_por,
            localizador=datos.localizador,
            asunto=datos.asunto,
        )
        casos.guardar_senal(repo, lote_id, doc_id, entrada, usuario_id=_usuario(request))
        return _documento_actual(repo, lote_id, doc_id)

    return _ejecutar(hacer)


@router.post(
    "/captura/senales/{senal_id}/quitar",
    response={200: DocumentoCapturaSalida, **ERRORES},
    summary="Quita una señal de un lote abierto",
)
def quitar_senal(request: HttpRequest, senal_id: int) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> DocumentoCapturaSalida:
        casos.quitar_senal(repo, senal_id, usuario_id=_usuario(request))
        lote_id, doc_id, _ = repo.senal_de_lote(senal_id) or ("", "", False)
        return _documento_actual(repo, lote_id, doc_id)

    return _ejecutar(hacer)


@router.post(
    "/captura/lotes/{lote_id}/documentos/{doc_id}/percepciones",
    response={200: PercepcionGuardadaSalida, **ERRORES},
    summary="Guarda una percepción (lo que se dice de un actor o un gobierno, con su tono y quién lo dice)",
)
def guardar_percepcion(
    request: HttpRequest, datos: PercepcionCapturaEntrada, lote_id: str = LOTE, doc_id: str = DOC
) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> PercepcionGuardadaSalida:
        entrada = EntradaPercepcion(
            localizador=datos.localizador,
            municipio=datos.municipio,
            sobre=datos.sobre,
            tono=datos.tono,
            quien=datos.quien,
            tema=datos.tema,
            asunto=datos.asunto,
            cita=datos.cita,
        )
        percepcion_id, avisos = casos.guardar_percepcion(
            repo, semillas.parametros(), lote_id, doc_id, entrada, usuario_id=_usuario(request)
        )
        return PercepcionGuardadaSalida(
            percepcion_id=percepcion_id,
            avisos=list(avisos),
            documento=_documento_actual(repo, lote_id, doc_id),
        )

    return _ejecutar(hacer)


@router.post(
    "/captura/percepciones/{percepcion_id}/quitar",
    response={200: DocumentoCapturaSalida, **ERRORES},
    summary="Quita una percepción de un lote abierto",
)
def quitar_percepcion(request: HttpRequest, percepcion_id: int) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> DocumentoCapturaSalida:
        casos.quitar_percepcion(repo, percepcion_id, usuario_id=_usuario(request))
        lote_id, doc_id, _ = repo.percepcion_de_lote(percepcion_id) or ("", "", False)
        return _documento_actual(repo, lote_id, doc_id)

    return _ejecutar(hacer)


@router.post(
    "/captura/lotes/{lote_id}/documentos/{doc_id}/estado",
    response={200: DocumentoCapturaSalida, **ERRORES},
    summary="Marca un documento como leído sin afirmaciones o lo vuelve a abrir",
)
def marcar(
    request: HttpRequest, datos: EstadoDocumentoEntrada, lote_id: str = LOTE, doc_id: str = DOC
) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> DocumentoCapturaSalida:
        casos.marcar_documento(repo, lote_id, doc_id, datos.estado, usuario_id=_usuario(request))
        return _documento_actual(repo, lote_id, doc_id)

    return _ejecutar(hacer)


@router.post(
    "/captura/lotes/{lote_id}/documentos/{doc_id}/anonimizacion",
    response={200: DocumentoCapturaSalida, **ERRORES},
    summary="Resuelve un nombre marcado por el detector: persona del público, actor público o no es nombre",
)
def anonimizar(
    request: HttpRequest, datos: MarcaNombreEntrada, lote_id: str = LOTE, doc_id: str = DOC
) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> DocumentoCapturaSalida:
        marca = Marca(datos.localizador, datos.inicio, datos.fin)
        casos.resolver_anonimizacion(
            repo, lote_id, doc_id, marca, datos.decision, usuario_id=_usuario(request)
        )
        return _documento_actual(repo, lote_id, doc_id)

    return _ejecutar(hacer)


@router.post(
    "/captura/lotes/{lote_id}/terminar",
    response={200: LoteCapturaSalida, **ERRORES},
    summary="Termina el lote: corre las reglas de hallazgos del discurso en tus campañas activas",
)
def terminar(request: HttpRequest, lote_id: str = LOTE) -> Any:
    repo = RepositorioCapturaOrm()

    def hacer() -> LoteCapturaSalida:
        casos.terminar_lote(repo, lote_id, usuario_id=_usuario(request))
        return _lote(casos.leer_lote(repo, lote_id).resumen)

    return _ejecutar(hacer)


# ---------------------------------------------------------------------------------------------- ficha


def _demanda(d: SenalesMunicipio, meses: int) -> DemandaSalida:
    return DemandaSalida(
        cvegeo=d.cvegeo,
        meses=meses,
        desde=d.desde,
        senales=d.senales,
        documentos=d.documentos,
        en_medio_propio=d.en_medio_propio,
        primera_fecha=d.primera_fecha,
        ultima_fecha=d.ultima_fecha,
        temas=[
            TemaDemandaSalida(
                clave=t.clave,
                descripcion=t.descripcion,
                ambito=t.ambito,
                documentos=t.documentos,
                en_medio_propio=t.en_medio_propio,
                por_tipo=[list(p) for p in t.por_tipo],
            )
            for t in d.temas
        ],
        por_mes=[MesDemandaSalida(mes=m, documentos=n, en_medio_propio=p) for m, n, p in d.meses],
        recientes=[SenalRecienteSalida(**r.__dict__) for r in d.recientes],
    )


@router.get(
    "/ficha/{cvegeo}/demanda",
    response=DemandaSalida,
    summary="Lo que se pide en un municipio: señales de quien publica, por tema y mes (no es encuesta)",
)
def demanda(
    request: HttpRequest,
    cvegeo: str = Path(..., pattern=r"^\d{5}$"),
    meses: int = Query(6, description="Periodo en meses hacia atrás: 0 (todo), 3, 6 o 12"),
) -> DemandaSalida:
    try:
        datos = consultas_demanda.demanda_del_municipio(cvegeo, meses=meses, hoy=timezone.localdate())
    except consultas_demanda.ClaveNoValida as e:
        raise HttpError(422, str(e)) from e
    return _demanda(datos, meses)


# ------------------------------------------------------------------------- recolección desde la SPA (C-36)


class ResultadoRecoleccionSalida(Schema):
    desde: date | None
    hasta: date | None
    consultas: int
    encontradas: int
    nuevas: int
    a_lectura_manual: int
    lotes: list[str]
    errores: int
    valida: bool = Field(description="Si cubrió su rango: al menos una consulta y no todas fallidas (C-34)")


class RecoleccionSalida(Schema):
    con_campana: bool = Field(description="Sin campaña activa no hay ritmo ni corrida que lanzar")
    activa: bool
    dia_semana: int | None = Field(description="0 = lunes")
    hora: str | None
    ultima_corrida: datetime | None
    ultimo: ResultadoRecoleccionSalida | None
    proxima: datetime | None
    en_curso: bool
    lectura_manual: int = Field(description="Notas que esperan lectura manual (medios que bloquean)")
    desde_sugerido: date
    hasta_sugerido: date = Field(description="No se incluye")
    max_dias: int


class CorridaEntrada(Schema):
    desde: date
    hasta: date = Field(description="No se incluye")


def _campana_contexto(request: HttpRequest) -> int | None:
    contexto = getattr(request, "campanas_contexto", [])
    return int(contexto[0]) if contexto else None


def _corrida_en_curso() -> bool:
    """Una corrida de prensa en la cola o en proceso (el broker ORM la conserva hasta que termina)."""
    from django_q.models import OrmQ

    for q in OrmQ.objects.all():
        try:
            if q.task().get("func") == FUNCION_CORRER:
                return True
        except Exception:  # un paquete ilegible de la cola no impide leer el estado
            registro.warning("Un paquete de la cola de tareas no se pudo leer", exc_info=True)
            continue
    return False


def _resultado(datos: dict[str, Any] | None) -> ResultadoRecoleccionSalida | None:
    if not datos:
        return None
    consultas = int(datos.get("consultas") or 0)
    errores = int(datos.get("errores") or 0)
    return ResultadoRecoleccionSalida(
        desde=datos.get("desde"),
        hasta=datos.get("hasta"),
        consultas=consultas,
        encontradas=int(datos.get("encontradas") or 0),
        nuevas=int(datos.get("nuevas") or 0),
        a_lectura_manual=int(datos.get("a_lectura_manual") or 0),
        lotes=[str(x) for x in datos.get("lotes") or []],
        errores=errores,
        valida=bool(datos.get("valida", programacion.corrida_valida(consultas, errores))),
    )


def _estado_recoleccion(request: HttpRequest) -> RecoleccionSalida:
    ahora = timezone.localtime()
    hoy = ahora.date()
    dias = semillas.parametros().dias_tramo
    campana = _campana_contexto(request)
    cfg = RecoleccionCampana.objects.filter(campana_id=campana).first() if campana is not None else None
    desde, hasta = programacion.rango_sugerido(
        cfg.ultima_hasta if cfg else None, cfg.traslape_dias if cfg else 0, hoy, dias
    )
    return RecoleccionSalida(
        con_campana=campana is not None,
        activa=bool(cfg.activa) if cfg else campana is not None,
        dia_semana=cfg.dia_semana if cfg else None,
        hora=cfg.hora.strftime("%H:%M") if cfg else None,
        ultima_corrida=cfg.ultima_corrida if cfg else None,
        ultimo=_resultado(cfg.ultimo_resultado) if cfg else None,
        proxima=(
            programacion.proxima(cfg.dia_semana, cfg.hora, cfg.ultima_corrida, ahora)
            if cfg and cfg.activa
            else None
        ),
        en_curso=_corrida_en_curso(),
        lectura_manual=LecturaManual.objects.filter(estado="pendiente").count(),
        desde_sugerido=desde,
        hasta_sugerido=hasta,
        max_dias=programacion.MAX_DIAS_CORRIDA,
    )


@router.get(
    "/captura/recoleccion", response=RecoleccionSalida, summary="Estado de la recolección de prensa (C-36)"
)
def recoleccion(request: HttpRequest) -> RecoleccionSalida:
    return _estado_recoleccion(request)


@router.post(
    "/captura/recoleccion/corridas",
    response={
        202: RecoleccionSalida,
        403: ErrorCapturaSalida,
        409: ErrorCapturaSalida,
        422: ErrorCapturaSalida,
    },
    summary="Lanza una búsqueda de prensa a mano (C-36), como «Lanzar corrida» del panel",
)
def lanzar_corrida(request: HttpRequest, entrada: CorridaEntrada) -> tuple[int, Any]:
    from django_q.tasks import async_task

    campana = _campana_contexto(request)
    if campana is None:
        return 403, ErrorCapturaSalida(detail="Elige una campaña activa para buscar notas")
    errores = programacion.validar_rango_manual(entrada.desde, entrada.hasta)
    if errores:
        return 422, ErrorCapturaSalida(detail=errores[0], errores=errores)
    if _corrida_en_curso():
        return 409, ErrorCapturaSalida(detail="Ya hay una búsqueda en curso; espera a que termine")
    async_task(
        FUNCION_CORRER,
        entrada.desde.isoformat(),
        entrada.hasta.isoformat(),
        _usuario(request),
        campana,
        task_name="recolectar_discurso_spa",
    )
    estado = _estado_recoleccion(request)
    estado.en_curso = True
    return 202, estado
