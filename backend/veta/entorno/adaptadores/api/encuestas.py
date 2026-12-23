"""Rutas de la captura de encuestas y de la bandeja de posibles encuestas (E8, sesión 4; UI-09 en la SPA).

Exige sesión con segundo factor (lo pone la API). Todo es público: las encuestas son de terceros (R10) y no
dependen de la campaña. La captura es humana (R7): el operador escribe o transcribe; el estudio en PDF se lee
por página para ayudarle, sin proponer números. El original de bronce no sale por aquí, solo su texto.
"""

from collections.abc import Callable
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from ninja import Field, File, Path, Query, Router, Schema
from ninja.files import UploadedFile

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.repositorio_encuestas import RepositorioEncuestasOrm
from veta.entorno.adaptadores.propuestas import servicios as servicios_propuestas
from veta.entorno.adaptadores.texto_archivos import paginas_pdf
from veta.entorno.aplicacion import captura_encuestas as casos
from veta.entorno.aplicacion import propuestas_encuesta as propuestas_casos
from veta.entorno.aplicacion.captura import EstadoNoPermitido, NoEncontrado
from veta.entorno.dominio.captura_encuestas import CapturaInvalida, EntradaFicha, EntradaResultado
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import uso_ia

router = Router(tags=["encuestas"])

ENCUESTA = Path(..., pattern=r"^[a-z0-9_]+$", max_length=80)
ARCHIVO = File(...)


class ErrorEncuestaSalida(Schema):
    detail: str
    errores: list[str] = []


ERRORES = {404: ErrorEncuestaSalida, 409: ErrorEncuestaSalida, 422: ErrorEncuestaSalida}


# ---------------------------------------------------------------------------------------------- esquemas


class OpcionEncuestaSalida(Schema):
    clave: str
    nombre: str
    grupo: str | None = None


class OpcionesEncuestaSalida(Schema):
    casas: list[OpcionEncuestaSalida]
    escenarios: list[OpcionEncuestaSalida]
    actores: list[OpcionEncuestaSalida]  # grupo = tipo del actor (contendiente, referente, partido, opción)
    metricas: list[OpcionEncuestaSalida]  # grupo = grupo de la serie (candidato, partido, opinión, otra)
    metodos: list[OpcionEncuestaSalida]
    registros: list[OpcionEncuestaSalida]
    coincidencias: list[OpcionEncuestaSalida]


class ResultadoEncuestaEntrada(Schema):
    escenario: str = Field(..., min_length=1, max_length=80)
    actor: str = Field(..., min_length=1, max_length=80)
    metrica: str = Field(..., min_length=1, max_length=80)
    valor: Decimal
    pagina: int | None = None
    nota: str = Field("", max_length=500)
    postulado_por: str | None = Field(None, max_length=80)  # partido o coalición (sesión 9)


class EscenarioNuevoEntrada(Schema):
    clave: str = Field(..., min_length=1, max_length=80)
    nombre: str = Field(..., min_length=1, max_length=200)


class EncuestaCapturaEntrada(Schema):
    casa: str = Field(..., min_length=1, max_length=40)
    cliente: str | None = Field(None, max_length=200)
    levantamiento_inicio: date | None = None
    levantamiento_fin: date | None = None
    muestra: int | None = None
    metodo: str | None = None
    margen_error: Decimal | None = None
    registrada_ante: str = "por_verificar"
    registro_evidencia: str = Field("", max_length=1000)
    metodologia_publica: bool = False
    fuente_primaria_url: str = Field("", max_length=1000)
    documento: str | None = Field(None, max_length=200)
    coincide_medio: str = "por_verificar"
    notas: str = Field("", max_length=2000)
    resultados: list[ResultadoEncuestaEntrada]
    escenarios_nuevos: list[EscenarioNuevoEntrada] = []
    posible_id: int | None = None


class EncuestaGuardadaSalida(Schema):
    encuesta_id: str
    version_id: int
    avisos: list[str]


class RetiroEntrada(Schema):
    motivo: str = Field(..., min_length=1, max_length=1000)


class AnotacionEntrada(Schema):
    coincide_medio: str | None = None
    registrada_ante: str | None = None
    registro_evidencia: str | None = Field(None, max_length=1000)


class PaginaSalida(Schema):
    numero: int
    texto: str


class EstudioSalida(Schema):
    nombre: str
    sha256: str
    paginas: int
    sin_texto: list[int]  # páginas sin texto (escaneadas): se transcriben viendo el PDF


class EstudioPaginasSalida(EstudioSalida):
    texto: list[PaginaSalida]


class PosibleEncuestaSalida(Schema):
    posible_id: int
    doc_id: str
    titulo: str
    fecha: date | None
    medio: str | None
    medio_propio: bool  # R8: no es independiente
    url: str
    terminos: list[str]
    casas: list[str]
    porcentajes: int
    estado: str
    encuesta_id: str | None
    motivo_descarte: str
    misma_encuesta: list[str]  # encuestas ya registradas que podrían ser la misma (casa y fecha cercana)


class ResolverPosibleEntrada(Schema):
    accion: Literal["descartar", "ya_registrada", "reabrir"]
    encuesta_id: str | None = None
    motivo: str = Field("", max_length=1000)


class DeteccionSalida(Schema):
    nuevas: int


# ---------------------------------------------------------------------------------------------- apoyo


def _usuario(request: HttpRequest) -> int | None:
    return getattr(request.user, "pk", None)


def _obtenido_por(request: HttpRequest) -> str:
    return f"usuario:{_usuario(request)}"


def _ejecutar[T](hacer: Callable[[], T]) -> T | tuple[int, ErrorEncuestaSalida]:
    """Corre el caso de uso en una transacción (lo guardado y su evento, juntos) y traduce sus errores."""
    try:
        with transaction.atomic():
            return hacer()
    except CapturaInvalida as e:
        return 422, ErrorEncuestaSalida(detail="Revisa lo capturado", errores=list(e.errores))
    except NoEncontrado as e:
        return 404, ErrorEncuestaSalida(detail=str(e))
    except EstadoNoPermitido as e:
        return 409, ErrorEncuestaSalida(detail=str(e))


def _entrada(d: EncuestaCapturaEntrada) -> tuple[EntradaFicha, list[EntradaResultado], dict[str, str]]:
    ficha = EntradaFicha(
        casa=d.casa,
        cliente=d.cliente,
        levantamiento_inicio=d.levantamiento_inicio,
        levantamiento_fin=d.levantamiento_fin,
        muestra=d.muestra,
        metodo=d.metodo or None,
        margen_error=d.margen_error,
        registrada_ante=d.registrada_ante,
        registro_evidencia=d.registro_evidencia,
        metodologia_publica=d.metodologia_publica,
        fuente_primaria_url=d.fuente_primaria_url,
        documento=d.documento or None,
        coincide_medio=d.coincide_medio,
        notas=d.notas,
    )
    resultados = [
        EntradaResultado(r.escenario, r.actor, r.metrica, r.valor, r.pagina, r.nota, r.postulado_por or None)
        for r in d.resultados
    ]
    return ficha, resultados, {e.clave: e.nombre for e in d.escenarios_nuevos}


def _estudio(e: Any, paginas: list[str]) -> dict[str, Any]:
    return {
        "nombre": e.nombre,
        "sha256": e.sha256,
        "paginas": e.paginas,
        "sin_texto": [i for i, t in enumerate(paginas, start=1) if not t.strip()],
    }


# ---------------------------------------------------------------------------------------------- rutas


@router.get(
    "/encuestas/captura/opciones",
    response=OpcionesEncuestaSalida,
    summary="Catálogos del formulario de captura de encuestas",
)
def opciones(request: HttpRequest) -> Any:
    from django.apps import apps

    from veta.entorno.adaptadores.orm.encuestas import CasaEncuestadora
    from veta.entorno.adaptadores.orm.verificacion import EscenarioEncuesta, MetricaSerie

    def dominio(modelo: str) -> list[dict[str, Any]]:
        m = apps.get_model("plataforma", modelo)
        return [
            {"clave": c, "nombre": n} for c, n in m.objects.order_by("orden").values_list("clave", "nombre")
        ]

    actor = apps.get_model("plataforma", "Actor")
    return {
        "casas": [{"clave": c.clave, "nombre": c.nombre} for c in CasaEncuestadora.objects.all()],
        "escenarios": [{"clave": e.clave, "nombre": e.nombre} for e in EscenarioEncuesta.objects.all()],
        "actores": [
            {"clave": c, "nombre": n, "grupo": t}
            for c, n, t in actor.objects.order_by("tipo_id", "nombre").values_list(
                "clave", "nombre", "tipo_id"
            )
        ],
        "metricas": [
            {"clave": m.metrica_id, "nombre": m.metrica.nombre, "grupo": m.grupo_id}  # type: ignore[attr-defined]
            for m in MetricaSerie.objects.select_related("metrica").order_by("metrica__orden")
        ],
        "metodos": dominio("DomMetodoEncuesta"),
        "registros": dominio("DomRegistradaAnte"),
        "coincidencias": dominio("DomCoincidenciaMedio"),
    }


@router.post(
    "/encuestas/captura",
    response={200: EncuestaGuardadaSalida, **ERRORES},
    summary="Registra una encuesta publicada (ficha técnica y resultados); entra a la serie",
)
def registrar(request: HttpRequest, datos: EncuestaCapturaEntrada) -> Any:
    def hacer() -> EncuestaGuardadaSalida:
        ficha, resultados, nuevos = _entrada(datos)
        r = casos.registrar(
            RepositorioEncuestasOrm(),
            ficha,
            resultados,
            escenarios_nuevos=nuevos,
            posible_id=datos.posible_id,
            usuario_id=_usuario(request),
            obtenido_por=_obtenido_por(request),
            hoy=timezone.localdate(),
        )
        return EncuestaGuardadaSalida(
            encuesta_id=r.encuesta_id, version_id=r.version_id, avisos=list(r.avisos)
        )

    return _ejecutar(hacer)


@router.put(
    "/encuestas/captura/{encuesta_id}",
    response={200: EncuestaGuardadaSalida, **ERRORES},
    summary="Corrige una encuesta capturada en VETA (las del paquete no se corrigen aquí)",
)
def corregir(request: HttpRequest, datos: EncuestaCapturaEntrada, encuesta_id: str = ENCUESTA) -> Any:
    def hacer() -> EncuestaGuardadaSalida:
        ficha, resultados, nuevos = _entrada(datos)
        r = casos.corregir(
            RepositorioEncuestasOrm(),
            encuesta_id,
            ficha,
            resultados,
            escenarios_nuevos=nuevos,
            usuario_id=_usuario(request),
            obtenido_por=_obtenido_por(request),
            hoy=timezone.localdate(),
        )
        return EncuestaGuardadaSalida(
            encuesta_id=r.encuesta_id, version_id=r.version_id, avisos=list(r.avisos)
        )

    return _ejecutar(hacer)


@router.post(
    "/encuestas/captura/{encuesta_id}/retirar",
    response={200: EncuestaGuardadaSalida, **ERRORES},
    summary="Retira una encuesta capturada en VETA (no se borra: queda sin vigencia, con su motivo)",
)
def retirar(request: HttpRequest, datos: RetiroEntrada, encuesta_id: str = ENCUESTA) -> Any:
    def hacer() -> EncuestaGuardadaSalida:
        v = casos.retirar(
            RepositorioEncuestasOrm(),
            encuesta_id,
            datos.motivo,
            usuario_id=_usuario(request),
            obtenido_por=_obtenido_por(request),
        )
        return EncuestaGuardadaSalida(encuesta_id=encuesta_id, version_id=v, avisos=[])

    return _ejecutar(hacer)


@router.patch(
    "/encuestas/captura/{encuesta_id}/anotaciones",
    response={204: None, **ERRORES},
    summary="Anota en cualquier encuesta el registro confirmado (con evidencia) y la coincidencia del medio",
)
def anotar(request: HttpRequest, datos: AnotacionEntrada, encuesta_id: str = ENCUESTA) -> Any:
    def hacer() -> tuple[int, None]:
        casos.anotar(
            RepositorioEncuestasOrm(),
            encuesta_id,
            coincide_medio=datos.coincide_medio,
            registrada_ante=datos.registrada_ante,
            registro_evidencia=datos.registro_evidencia,
            usuario_id=_usuario(request),
        )
        return 204, None

    return _ejecutar(hacer)


@router.post(
    "/encuestas/captura/{encuesta_id}/estudio",
    response={200: EstudioSalida, **ERRORES},
    summary="Adjunta el estudio en PDF (M-05): se guarda en bronce por su huella y se lee por página",
)
def adjuntar_estudio(
    request: HttpRequest, encuesta_id: str = ENCUESTA, archivo: UploadedFile = ARCHIVO
) -> Any:
    def hacer() -> dict[str, Any]:
        contenido = archivo.read()
        e = casos.adjuntar_estudio(
            RepositorioEncuestasOrm(),
            encuesta_id,
            archivo.name or f"{encuesta_id}.pdf",
            contenido,
            leer_paginas=paginas_pdf,
            max_mb=semillas.reglas_deteccion().max_mb_estudio,
            usuario_id=_usuario(request),
        )
        return _estudio(e, paginas_pdf(contenido))

    return _ejecutar(hacer)


@router.get(
    "/encuestas/captura/{encuesta_id}/estudio",
    response={200: EstudioPaginasSalida, **ERRORES},
    summary="Texto del estudio en PDF por página, para transcribir la ficha y los resultados",
)
def leer_estudio(request: HttpRequest, encuesta_id: str = ENCUESTA) -> Any:
    def hacer() -> dict[str, Any]:
        e, paginas = casos.paginas_estudio(
            RepositorioEncuestasOrm(), encuesta_id, leer_paginas=paginas_pdf, leer=red.leer_original
        )
        return {
            **_estudio(e, paginas),
            "texto": [{"numero": i, "texto": t} for i, t in enumerate(paginas, start=1)],
        }

    return _ejecutar(hacer)


@router.get(
    "/encuestas/posibles",
    response={200: list[PosibleEncuestaSalida], **ERRORES},
    summary="Bandeja de notas que parecen difundir una encuesta (con la que podría ser la misma)",
)
def posibles(request: HttpRequest, estado: str | None = Query("pendiente")) -> Any:
    def hacer() -> list[dict[str, Any]]:
        filas = casos.bandeja(RepositorioEncuestasOrm(), semillas.reglas_deteccion(), estado or None)
        return [
            {
                "posible_id": x.posible.posible_id,
                "doc_id": x.posible.doc_id,
                "titulo": x.posible.titulo,
                "fecha": x.posible.fecha,
                "medio": x.posible.medio,
                "medio_propio": x.posible.medio_propio,
                "url": x.posible.url,
                "terminos": list(x.posible.terminos),
                "casas": list(x.posible.casas),
                "porcentajes": x.posible.porcentajes,
                "estado": x.posible.estado,
                "encuesta_id": x.posible.encuesta,
                "motivo_descarte": x.posible.motivo_descarte,
                "misma_encuesta": list(x.misma_encuesta),
            }
            for x in filas
        ]

    return _ejecutar(hacer)


@router.post(
    "/encuestas/posibles/{posible_id}/resolver",
    response={204: None, **ERRORES},
    summary="Descarta una posible encuesta, la liga a una ya registrada o la reabre",
)
def resolver(request: HttpRequest, posible_id: int, datos: ResolverPosibleEntrada) -> Any:
    def hacer() -> tuple[int, None]:
        casos.resolver(
            RepositorioEncuestasOrm(),
            posible_id,
            datos.accion,
            encuesta=datos.encuesta_id,
            motivo=datos.motivo,
            usuario_id=_usuario(request),
        )
        return 204, None

    return _ejecutar(hacer)


@router.post(
    "/encuestas/posibles/detectar",
    response=DeteccionSalida,
    summary="Pasa por el detector los textos que aún no se revisaron (también corre con cada recolección)",
)
def detectar(request: HttpRequest) -> Any:
    with transaction.atomic():
        return {"nuevas": casos.detectar_posibles(RepositorioEncuestasOrm(), semillas.reglas_deteccion())}


# ------------------------------------------------------------------------- propuestas de números (sesión 6)


class PropuestaSalida(Schema):
    origen: str  # tabla, texto, ocr o ia
    referencia: str  # de dónde sale: «§12», «p. 3, tabla 1, fila 4»
    valor: Decimal
    actor: str | None  # None: la etiqueta no es un actor del catálogo
    etiqueta: str
    metrica: str | None
    contexto: str
    bloque: str  # para agrupar (un escenario suele ser un bloque); el escenario lo elige el operador
    pagina: int | None
    encabezado: str
    modelo: str  # solo en las de IA


class DecisionIAEntrada(Schema):
    decision: Literal["aceptado", "corregido", "rechazado"]


class PropuestasSalida(Schema):
    propuestas: list[PropuestaSalida]
    avisos: list[str]
    uso_ia: int | None  # registro en operacion.uso_ia cuando propuso un asistente


def _propuestas(r: propuestas_casos.Respuesta) -> dict[str, Any]:
    return {"propuestas": [asdict(p) for p in r.propuestas], "avisos": r.avisos, "uso_ia": r.uso_ia}


@router.get(
    "/encuestas/propuestas",
    response={200: PropuestasSalida, **ERRORES},
    summary="Propuestas de números desde la nota que difunde la encuesta (se revisan antes de guardar, R7)",
)
def propuestas_de_nota(request: HttpRequest, doc_id: str = Query(..., max_length=200)) -> Any:
    def hacer() -> dict[str, Any]:
        return _propuestas(
            propuestas_casos.de_nota(servicios_propuestas(), doc_id, usuario_id=_usuario(request))
        )

    return _ejecutar(hacer)


@router.get(
    "/encuestas/captura/{encuesta_id}/estudio/propuestas",
    response={200: PropuestasSalida, **ERRORES},
    summary="Propuestas de números desde el estudio en PDF: tablas, texto por página y OCR de lo escaneado",
)
def propuestas_de_estudio(request: HttpRequest, encuesta_id: str = ENCUESTA) -> Any:
    def hacer() -> dict[str, Any]:
        return _propuestas(
            propuestas_casos.de_estudio(servicios_propuestas(), RepositorioEncuestasOrm(), encuesta_id)
        )

    return _ejecutar(hacer)


@router.post(
    "/encuestas/propuestas/imagen",
    response={200: PropuestasSalida, **ERRORES},
    summary="Propuestas de números desde una imagen de la encuesta (OCR); la imagen no se guarda",
)
def propuestas_de_imagen(request: HttpRequest, archivo: UploadedFile = ARCHIVO) -> Any:
    def hacer() -> dict[str, Any]:
        maximo = semillas.reglas_deteccion().max_mb_estudio * 1024 * 1024
        return _propuestas(
            propuestas_casos.de_imagen(servicios_propuestas(), archivo.read(), max_bytes=maximo)
        )

    return _ejecutar(hacer)


@router.post(
    "/encuestas/propuestas/uso-ia/{uso_id}",
    response={204: None, 404: ErrorEncuestaSalida},
    summary="Anota la decisión de la persona sobre lo que propuso una IA (R7, RT-12)",
)
def decidir_uso_ia(request: HttpRequest, uso_id: int, datos: DecisionIAEntrada) -> Any:
    if not uso_ia.decidir(uso_id, datos.decision, _usuario(request)):
        return 404, ErrorEncuestaSalida(detail="Ese uso de IA no existe")
    return 204, None
