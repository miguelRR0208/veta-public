"""API de la extracción de un lote por archivo (C-61, ADR-052): «Exportar lote» y «Subir extracción»."""

from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import File, Router, Schema
from ninja.files import UploadedFile

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.extraccion_lote import ExtraccionLoteOrm
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.tareas import importacion
from veta.entorno.aplicacion import captura as casos_captura
from veta.entorno.aplicacion import extraccion_lote as casos
from veta.entorno.aplicacion.importar_discurso import CONJUNTO_DISCURSO
from veta.entorno.dominio.extraccion_lote import ExtraccionInvalida
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import uso_ia

from .captura import ERRORES, LOTE, ErrorCapturaSalida, _usuario

router = Router(tags=["captura"])
ARCHIVO = File(...)


class ExtraccionSalida(Schema):
    lote_id: str
    version_id: int
    estado_carga: str
    filas_leidas: int
    filas_cargadas: int
    filas_detenidas: int
    capturados: int
    sin_afirmaciones: int
    pendientes: int
    terminado: bool
    avisos: list[str]


@router.get(
    "/captura/lotes/{lote_id}/exportar",
    response={200: None, 404: ErrorCapturaSalida},
    summary="Exporta el lote en un ZIP: texto numerado, instrucciones y plantilla del paquete para extraer",
)
def exportar(request: HttpRequest, lote_id: str = LOTE) -> Any:
    try:
        with transaction.atomic():
            nombre, contenido = casos.exportar_lote(
                ExtraccionLoteOrm(),
                lote_id,
                instrucciones=semillas.leer_texto(casos.INSTRUCCIONES),
                ahora=timezone.now(),
                usuario_id=_usuario(request),
            )
    except casos.LoteInexistente as e:
        return 404, ErrorCapturaSalida(detail=str(e))
    respuesta = HttpResponse(contenido, content_type="application/zip")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@router.post(
    "/captura/lotes/{lote_id}/extraccion",
    response={200: ExtraccionSalida, 413: ErrorCapturaSalida, **ERRORES},
    summary="Importa la extracción del lote (las tablas de «paquete» en un ZIP); completa, lo termina",
)
def subir_extraccion(request: HttpRequest, lote_id: str = LOTE, archivo: UploadedFile = ARCHIVO) -> Any:
    maximo = int(settings.VETA_SUBIDA_MAX_BYTES)
    if archivo.size and archivo.size > maximo:
        return 413, ErrorCapturaSalida(detail=f"El archivo supera el máximo de {maximo // 1_048_576} MB")
    usuario = _usuario(request)
    contenido = archivo.read()

    def registrar_version(nombre: str, datos: bytes, ficha: Any) -> int:
        return red.registrar_corrida(
            CONJUNTO_DISCURSO[0],
            CONJUNTO_DISCURSO[1],
            nombre,
            datos,
            obtenido_por=f"usuario:{usuario}",
            ficha=ficha,
        )

    def terminar(lote: str) -> None:
        casos_captura.terminar_lote(RepositorioCapturaOrm(), lote, usuario_id=usuario)

    try:
        with transaction.atomic():
            r = casos.importar_extraccion(
                ExtraccionLoteOrm(),
                lote_id,
                contenido,
                usuario_id=usuario,
                ahora=timezone.now(),
                registrar_version=registrar_version,
                importar=importacion.importar,
                terminar=terminar,
                registrar_uso_ia=uso_ia.registrar,
                decidir_uso_ia=uso_ia.decidir,
            )
    except casos.LoteInexistente as e:
        return 404, ErrorCapturaSalida(detail=str(e))
    except ExtraccionInvalida as e:
        return 422, ErrorCapturaSalida(
            detail="El archivo no es la extracción de este lote", errores=e.errores
        )
    except casos_captura.EstadoNoPermitido as e:
        return 409, ErrorCapturaSalida(detail=str(e))
    return ExtraccionSalida(
        lote_id=r.lote_id,
        version_id=r.version_id,
        estado_carga=r.estado_carga,
        filas_leidas=r.filas_leidas,
        filas_cargadas=r.filas_cargadas,
        filas_detenidas=r.filas_detenidas,
        capturados=r.capturados,
        sin_afirmaciones=r.sin_afirmaciones,
        pendientes=r.pendientes,
        terminado=r.terminado,
        avisos=r.avisos,
    )
