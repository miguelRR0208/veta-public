"""Exportaciones por la API (UI-12; E5, sesión 3; RF-G-08, RT-08, IC-17, ADR-011).

- `POST /api/exportaciones` valida y encola (202): el archivo lo genera el trabajador.
- `GET /api/exportaciones` es el registro de lo exportado y para quién; `GET /api/exportaciones/{id}`, su
  estado; `GET /api/exportaciones/{id}/archivo`, la descarga cuando está lista.
- `POST /api/exportaciones/vista-previa` devuelve los datos que dibuja la vista de impresión (UI-12).
- `GET /api/exportaciones/opciones` (E9, sesión 4): las semanas cerradas recientes para el reporte semanal
  y los rivales de la campaña para la ficha de rival.

Solo la campaña activa (seguridad por fila, RT-05): sin campaña activa responde 403 y una exportación de
otra campaña no existe (404). Un entregable inválido o con algo sin revisar (R7) responde 422; uno con
encuestas dentro de la veda (L-05), 409.
"""

from datetime import date, datetime, timedelta
from typing import Any, Literal

from django.db import transaction
from django.http import FileResponse, HttpRequest
from django.utils import timezone
from ninja import Field, Path, Query, Router, Schema
from ninja.errors import HttpError

from veta.entorno.aplicacion import conversacion
from veta.entregables.aplicacion import exportar as casos
from veta.entregables.dominio.entregable import (
    EntregableInvalido,
    EnVeda,
    NoEncontrado,
    Solicitud,
    ultima_semana_cerrada,
)
from veta.entregables.puertos.entregables import ExportacionLeida

from ..almacen import AlmacenArchivos
from ..orm.lector import LectorEntregablesOrm
from ..orm.repositorio import RepositorioExportacionesOrm
from ..tareas.exportar import ColaDjangoQ

router = Router(tags=["entregables"])
ERRORES = {403: dict[str, str], 404: dict[str, str], 409: dict[str, str], 422: dict[str, str]}
TIPOS_MIME = {
    "pdf": "application/pdf",
    "png": "image/png",
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _campana(request: HttpRequest) -> int:
    contexto = getattr(request, "campanas_contexto", [])
    if not contexto:
        raise HttpError(403, "Elige una campaña activa para exportar")
    return int(contexto[0])


class SolicitudEntrada(Schema):
    tipo: Literal[
        "resumen_municipal",
        "hallazgos",
        "diagnostico",
        "escenarios",
        "reporte_semanal",
        "ficha_rival",
        "resumen_informativo",
    ]
    formato: Literal["pdf", "png", "csv", "xlsx"]
    destinatario: str = Field(..., max_length=200, description="Para quién es (RT-08)")
    cvegeo: str | None = Field(
        None, max_length=5, description="Municipio del resumen municipal o informativo"
    )
    escenario_id: int | None = Field(None, ge=1, description="Escenario de alianza")
    hallazgos: list[str] | None = Field(
        None, max_length=200, description="Hallazgos elegidos; vacío = todos los revisados y vigentes"
    )
    semana: date | None = Field(
        None, description="Reporte semanal: el lunes de una semana cerrada; vacío = la última cerrada"
    )
    actor: str | None = Field(None, max_length=60, description="Ficha de rival: la clave del actor")

    def solicitud(self, hoy: date) -> Solicitud:
        semana = self.semana
        if self.tipo == "reporte_semanal" and semana is None:
            semana = ultima_semana_cerrada(hoy)
        return Solicitud(
            self.tipo,
            self.formato,
            self.destinatario,
            cvegeo=self.cvegeo,
            escenario_id=self.escenario_id,
            hallazgos=None if self.hallazgos is None else tuple(self.hallazgos),
            semana=semana,
            actor=self.actor,
        )


class ExportacionSalida(Schema):
    id: int
    tipo: str
    formato: str
    destinatario: str
    parametros: dict[str, Any]
    estado: Literal["encolada", "lista", "fallida"]
    creado_en: datetime
    terminado_en: datetime | None
    sha256: str | None
    bytes: int | None
    fuentes: list[str]
    error: str | None
    descarga: str | None = Field(description="Ruta de la descarga cuando el archivo está listo")


def _salida(e: ExportacionLeida) -> ExportacionSalida:
    s = e.solicitud
    return ExportacionSalida(
        id=e.id,
        tipo=s.tipo,
        formato=s.formato,
        destinatario=s.destinatario,
        parametros=s.parametros(),
        estado=e.estado,  # type: ignore[arg-type]
        creado_en=e.creado_en,
        terminado_en=e.terminado_en,
        sha256=e.sha256,
        bytes=e.bytes,
        fuentes=list(e.fuentes),
        error=e.error,
        descarga=f"/api/exportaciones/{e.id}/archivo" if e.estado == "lista" else None,
    )


def _errores(error: Exception) -> HttpError:
    if isinstance(error, NoEncontrado):
        return HttpError(404, str(error))
    if isinstance(error, EnVeda):
        return HttpError(409, str(error))
    return HttpError(422, str(error))


@router.post(
    "/exportaciones",
    response={202: ExportacionSalida, **ERRORES},
    summary="Pide un entregable: lo valida, lo registra y el trabajador genera el archivo",
)
def crear(request: HttpRequest, datos: SolicitudEntrada) -> tuple[int, ExportacionSalida]:
    campana = _campana(request)
    usuario = getattr(request.user, "pk", None)
    repo = RepositorioExportacionesOrm()
    try:
        solicitud = datos.solicitud(timezone.localdate())
        with transaction.atomic():
            id_ = casos.solicitar(
                campana,
                solicitud,
                usuario_id=usuario,
                hoy=timezone.localdate(),
                ajustes=casos.ajustes_de_campana(campana),
                lector=LectorEntregablesOrm(),
                repo=repo,
                cola=ColaDjangoQ(),
            )
    except (EntregableInvalido, NoEncontrado) as error:
        raise _errores(error) from error
    leida = repo.leer(campana, id_)
    assert leida is not None  # noqa: S101  se acaba de crear en la misma campaña
    return 202, _salida(leida)


@router.post(
    "/exportaciones/vista-previa",
    response={200: dict[str, Any], **ERRORES},
    summary="Los datos que dibuja la vista de impresión, sin archivo ni registro (UI-12)",
)
def vista_previa(request: HttpRequest, datos: SolicitudEntrada) -> dict[str, Any]:
    campana = _campana(request)
    try:
        return casos.vista_previa(
            campana,
            datos.solicitud(timezone.localdate()),
            hoy=timezone.localdate(),
            ajustes=casos.ajustes_de_campana(campana),
            lector=LectorEntregablesOrm(),
        )
    except (EntregableInvalido, NoEncontrado) as error:
        raise _errores(error) from error


@router.get(
    "/exportaciones",
    response={200: list[ExportacionSalida], 403: dict[str, str]},
    summary="Registro de lo exportado y para quién, de lo más reciente a lo más antiguo",
)
def registro(request: HttpRequest, limite: int = Query(50, ge=1, le=200)) -> list[ExportacionSalida]:
    campana = _campana(request)
    return [_salida(e) for e in RepositorioExportacionesOrm().listar(campana, limite)]


class RivalOpcion(Schema):
    clave: str
    nombre: str


class OpcionesSalida(Schema):
    semanas: list[date] = Field(description="Lunes de las últimas semanas cerradas, de la más reciente atrás")
    rivales: list[RivalOpcion]


SEMANAS_OPCION = 8


@router.get(
    "/exportaciones/opciones",
    response={200: OpcionesSalida, 403: dict[str, str]},
    summary="Semanas cerradas para el reporte semanal y rivales de la campaña para su ficha (UI-12)",
)
def opciones(request: HttpRequest) -> OpcionesSalida:
    campana = _campana(request)
    ultima = ultima_semana_cerrada(timezone.localdate())
    ctx = conversacion.contexto(campana)
    return OpcionesSalida(
        semanas=[ultima - timedelta(weeks=k) for k in range(SEMANAS_OPCION)],
        rivales=[RivalOpcion(clave=r, nombre=ctx.nombres.get(r, r)) for r in ctx.rivales],
    )


def _leer(request: HttpRequest, exportacion_id: int) -> ExportacionLeida:
    leida = RepositorioExportacionesOrm().leer(_campana(request), exportacion_id)
    if leida is None:
        raise HttpError(404, f"No existe la exportación {exportacion_id} en la campaña")
    return leida


@router.get(
    "/exportaciones/{exportacion_id}",
    response={200: ExportacionSalida, **ERRORES},
    summary="Estado de una exportación",
)
def estado(request: HttpRequest, exportacion_id: int = Path(..., ge=1)) -> ExportacionSalida:
    return _salida(_leer(request, exportacion_id))


@router.get(
    "/exportaciones/{exportacion_id}/archivo",
    response={200: None, **ERRORES},
    summary="Descarga el archivo de una exportación lista",
)
def archivo(request: HttpRequest, exportacion_id: int = Path(..., ge=1)) -> FileResponse:
    e = _leer(request, exportacion_id)
    if e.estado != "lista" or e.ruta is None:
        raise HttpError(
            409, "El archivo todavía no está listo" if e.estado == "encolada" else "La exportación falló"
        )
    ruta = AlmacenArchivos().ruta(e.ruta)
    if not ruta.is_file():
        raise HttpError(404, "El archivo ya no está en el volumen de exportaciones")
    respuesta = FileResponse(ruta.open("rb"), as_attachment=True, filename=ruta.name)
    respuesta["Content-Type"] = TIPOS_MIME[e.solicitud.formato]
    respuesta["Cache-Control"] = "no-store"
    return respuesta
