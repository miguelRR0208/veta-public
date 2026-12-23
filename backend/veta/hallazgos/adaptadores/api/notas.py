"""Notas privadas de la campaña por la API (`campana.nota`; E5, sesión 2).

Solo la campaña activa de la sesión (RT-05): sin campaña activa responde 403 y una nota de otra campaña no
existe (404). Una nota va suelta o ligada a un territorio (`cvegeo`), un actor (clave) o un hallazgo (id de
negocio). R2: es texto libre; no escribas datos de personas.
"""

from datetime import datetime
from typing import Literal

from django.db import transaction
from django.http import HttpRequest
from ninja import Field, Router, Schema
from ninja.errors import HttpError

from veta.hallazgos.aplicacion import notas as casos
from veta.hallazgos.dominio.nota import MAXIMO, NotaInvalida

from ..orm.hallazgo import Nota
from ..orm.repositorio_notas import RepositorioNotasOrm, claves_de_ligas
from .bandeja import campana_activa

router = Router(tags=["hallazgos"])
ERRORES = {403: dict[str, str], 404: dict[str, str], 422: dict[str, str]}
AVISO_R2 = "Nota privada de la campaña. No escribas datos de personas (R2)."
Ligada = Literal["territorio", "actor", "hallazgo"]


class NotaEntrada(Schema):
    texto: str = Field(..., max_length=MAXIMO + 100, description=AVISO_R2)
    ligada_tipo: Ligada | None = None
    ligada_clave: str | None = Field(None, max_length=40)


class NotaCambio(Schema):
    texto: str = Field(..., max_length=MAXIMO + 100, description=AVISO_R2)


class NotaSalida(Schema):
    id: int
    texto: str
    ligada_tipo: str | None
    ligada_clave: str | None
    creado_en: datetime
    actualizado_en: datetime


def _salida(notas: list[Nota]) -> list[NotaSalida]:
    claves = claves_de_ligas(notas)
    return [
        NotaSalida(
            id=n.pk,
            texto=n.texto,
            ligada_tipo=n.ligada_tipo,
            ligada_clave=claves.get((n.ligada_tipo, n.ligada_id)) if n.ligada_tipo and n.ligada_id else None,
            creado_en=n.creado_en,
            actualizado_en=n.actualizado_en,
        )
        for n in notas
    ]


def _una(campana: int, nota_id: int) -> NotaSalida:
    return _salida(list(Nota.objects.filter(campana_id=campana, pk=nota_id)))[0]


@router.get("/notas", response={200: list[NotaSalida], **ERRORES}, summary="Notas de la campaña activa")
def listar(
    request: HttpRequest, ligada_tipo: Ligada | None = None, ligada_clave: str | None = None
) -> list[NotaSalida]:
    campana = campana_activa(request)
    notas = Nota.objects.filter(campana_id=campana)
    if ligada_tipo is not None:
        notas = notas.filter(ligada_tipo=ligada_tipo)
        if ligada_clave is not None:
            ligada_id = RepositorioNotasOrm().resolver(campana, ligada_tipo, ligada_clave)
            notas = notas.filter(ligada_id=ligada_id)
    return _salida(list(notas[:1000]))


@router.post("/notas", response={201: NotaSalida, **ERRORES}, summary=AVISO_R2)
def crear(request: HttpRequest, datos: NotaEntrada) -> tuple[int, NotaSalida]:
    campana = campana_activa(request)
    try:
        with transaction.atomic():
            nota_id = casos.crear_nota(
                campana,
                texto=datos.texto,
                ligada_tipo=datos.ligada_tipo,
                ligada_clave=datos.ligada_clave,
                repo=RepositorioNotasOrm(),
                usuario_id=getattr(request.user, "pk", None),
            )
    except casos.NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    except NotaInvalida as error:
        raise HttpError(422, str(error)) from error
    return 201, _una(campana, nota_id)


@router.put("/notas/{nota_id}", response={200: NotaSalida, **ERRORES}, summary="Cambiar el texto de una nota")
def editar(request: HttpRequest, nota_id: int, datos: NotaCambio) -> NotaSalida:
    campana = campana_activa(request)
    try:
        with transaction.atomic():
            casos.editar_nota(
                campana,
                nota_id,
                texto=datos.texto,
                repo=RepositorioNotasOrm(),
                usuario_id=getattr(request.user, "pk", None),
            )
    except casos.NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    except NotaInvalida as error:
        raise HttpError(422, str(error)) from error
    return _una(campana, nota_id)


@router.delete("/notas/{nota_id}", response={204: None, **ERRORES}, summary="Borrar una nota")
def borrar(request: HttpRequest, nota_id: int) -> tuple[int, None]:
    campana = campana_activa(request)
    try:
        with transaction.atomic():
            casos.borrar_nota(
                campana, nota_id, repo=RepositorioNotasOrm(), usuario_id=getattr(request.user, "pk", None)
            )
    except casos.NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    return 204, None
