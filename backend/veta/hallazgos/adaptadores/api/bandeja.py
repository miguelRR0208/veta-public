"""Bandeja de hallazgos por la API (UI-10; E5, sesión 2; ADR-011, ADR-031, R7).

Lee y escribe solo la campaña activa de la sesión (seguridad por fila, RT-05); sin campaña activa responde
403 y un hallazgo de otra campaña no existe (404). Cada hallazgo dice la regla que lo produjo (R7) y su
evidencia como tipo y clave: la pantalla la abre con `GET /api/evidencia/{tipo}/{clave}` (afirmaciones,
propuestas, cifras, eventos…) o con `GET /api/dato/{referencia_id}` (valores de indicador). Las acciones
devuelven el hallazgo que queda vigente; un hallazgo caducado responde 409 y uno inválido (sin evidencia,
números que no están en la evidencia) 422. 8 dic 2026: cada hallazgo trae los `datos` de la tarjeta de su
regla y la marca de atención de los hallazgos sin regla; «devolver» regresa a borradores (C-40).
"""

from collections.abc import Callable
from datetime import date, datetime
from typing import Any, Literal

from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpRequest
from django.utils import timezone
from ninja import Field, Path, Query, Router, Schema
from ninja.errors import HttpError

from veta.hallazgos.aplicacion import revision as casos
from veta.hallazgos.dominio.conversacion import datos_de_alerta
from veta.hallazgos.dominio.hallazgo import HallazgoCaducado, HallazgoInvalido, exportable

from ..orm.hallazgo import Hallazgo, HallazgoActor, HallazgoEvidencia, HallazgoTema
from ..orm.repositorio_revision import RepositorioRevisionOrm

router = Router(tags=["hallazgos"])
ERRORES = {403: dict[str, str], 404: dict[str, str], 409: dict[str, str], 422: dict[str, str]}
ESTADOS = ("borrador", "revisado", "descartado")
Estado = Literal["borrador", "revisado", "descartado"]
Vigencia = Literal["vigentes", "caducados", "todos"]
ID = Path(..., max_length=20, pattern=r"^[a-z]-[0-9]+$")


def campana_activa(request: HttpRequest) -> int:
    contexto = getattr(request, "campanas_contexto", [])
    if not contexto:
        raise HttpError(403, "Elige una campaña activa para ver sus hallazgos")
    return int(contexto[0])


def _usuario(request: HttpRequest) -> int | None:
    return getattr(request.user, "pk", None)


class HallazgoResumen(Schema):
    hallazgo_id: str
    fecha: date
    oracion: str
    tipo: str
    confianza: str
    estado: str
    origen: str
    regla: str | None = Field(description="Regla que lo produjo (R7); nula si lo escribió una persona")
    caducidad: date
    caducado: bool
    motivo_caducidad: str | None
    comparable: bool | None
    marcas: list[str]
    reemplaza: str | None
    reemplazado_por: str | None
    revisado_en: datetime | None
    exportable: bool
    datos: dict[str, Any] = Field(
        description="Lo que la tarjeta de su regla necesita (listas y números); vacío si no es de regla"
    )
    atencion: Literal["informacion_nueva", "evidencia_retirada"] | None = Field(
        description="Marca de un hallazgo sin regla: información nueva o evidencia retirada (no se exporta)"
    )
    atencion_en: datetime | None
    atencion_detalle: dict[str, Any] = Field(description="Referencias de lo nuevo o lo retirado y su total")


class Conteos(Schema):
    borrador: int
    revisado: int
    descartado: int
    caducados: int


class BandejaSalida(Schema):
    conteos: Conteos
    hallazgos: list[HallazgoResumen]


class EvidenciaHallazgo(Schema):
    tipo: str
    clave: str
    referencia_id: int


class Etiqueta(Schema):
    clave: str
    nombre: str


class PasoRastro(Schema):
    hallazgo_id: str
    fecha: date
    origen: str
    motivo_caducidad: str | None


class HallazgoDetalle(HallazgoResumen):
    base_calculo: str | None
    evento_caducidad: str | None
    evidencia: list[EvidenciaHallazgo]
    actores: list[Etiqueta]
    temas: list[Etiqueta]
    municipios: list[str]
    rastro: list[PasoRastro] = Field(description="Los que reemplazó, del más reciente al más antiguo")


class CorreccionEntrada(Schema):
    oracion: str = Field(..., max_length=2000)
    tipo: str | None = Field(None, max_length=40)
    confianza: Literal["alta", "media", "baja"] | None = None


class ReemplazoEntrada(Schema):
    por: str = Field(..., max_length=20, pattern=r"^[a-z]-[0-9]+$")


def _resumen(h: Hallazgo, reemplazado_por: str | None) -> HallazgoResumen:
    caducado = h.caducado_en is not None
    return HallazgoResumen(
        hallazgo_id=h.hallazgo_id,
        fecha=h.fecha,
        oracion=h.oracion,
        tipo=h.tipo_id,
        confianza=h.confianza_id,
        estado=str(h.estado_id),
        origen=h.origen_id,
        regla=h.regla,
        caducidad=h.caducidad,
        caducado=caducado,
        motivo_caducidad=h.motivo_caducidad,
        comparable=h.comparable,
        marcas=list(h.marcas or ()),
        reemplaza=h.reemplaza.hallazgo_id if h.reemplaza_id and h.reemplaza else None,
        reemplazado_por=reemplazado_por,
        revisado_en=h.revisado_en,
        exportable=exportable(str(h.estado_id), caducado=caducado, atencion=h.atencion),
        datos=dict(h.datos or {}) or (datos_de_alerta(h.valores or {}) if h.regla == "alerta" else {}),
        atencion=h.atencion,  # type: ignore[arg-type]
        atencion_en=h.atencion_en,
        atencion_detalle=dict(h.atencion_detalle or {}),
    )


def _reemplazantes(campana_id: int, ids: list[int]) -> dict[int, str]:
    return dict(
        Hallazgo.objects.filter(campana_id=campana_id, reemplaza_id__in=ids).values_list(
            "reemplaza_id", "hallazgo_id"
        )
    )


@router.get(
    "/hallazgos",
    response={200: BandejaSalida, **ERRORES},
    summary="Bandeja de hallazgos de la campaña activa, por estado y vigencia",
)
def bandeja(
    request: HttpRequest,
    estado: Estado | None = None,
    vigencia: Vigencia = "vigentes",
    limite: int = Query(500, ge=1, le=2000),
) -> BandejaSalida:
    campana = campana_activa(request)
    todos = Hallazgo.objects.filter(campana_id=campana)
    conteo = todos.aggregate(
        caducados=Count("id", filter=Q(caducado_en__isnull=False)),
        **{e: Count("id", filter=Q(caducado_en__isnull=True, estado_id=e)) for e in ESTADOS},
    )
    filtrados = todos.select_related("reemplaza").order_by("-fecha", "-id")
    if estado is not None:
        filtrados = filtrados.filter(estado_id=estado)
    if vigencia != "todos":
        filtrados = filtrados.filter(caducado_en__isnull=vigencia == "vigentes")
    hallazgos = list(filtrados[:limite])
    por = _reemplazantes(campana, [h.pk for h in hallazgos])
    return BandejaSalida(conteos=Conteos(**conteo), hallazgos=[_resumen(h, por.get(h.pk)) for h in hallazgos])


def _detalle(campana: int, hallazgo_id: str) -> HallazgoDetalle:
    h = (
        Hallazgo.objects.filter(campana_id=campana, hallazgo_id=hallazgo_id)
        .select_related("reemplaza")
        .first()
    )
    if h is None:
        raise HttpError(404, f"No existe el hallazgo {hallazgo_id} en la campaña")
    rastro: list[PasoRastro] = []
    anterior = h.reemplaza
    while anterior is not None and len(rastro) < 50:
        rastro.append(
            PasoRastro(
                hallazgo_id=anterior.hallazgo_id,
                fecha=anterior.fecha,
                origen=anterior.origen_id,
                motivo_caducidad=anterior.motivo_caducidad,
            )
        )
        anterior = anterior.reemplaza
    resumen = _resumen(h, _reemplazantes(campana, [h.pk]).get(h.pk))
    return HallazgoDetalle(
        **resumen.model_dump(),
        base_calculo=h.base_calculo,
        evento_caducidad=h.evento_caducidad,
        evidencia=[
            EvidenciaHallazgo(tipo=t, clave=c, referencia_id=r)
            for t, c, r in HallazgoEvidencia.objects.filter(hallazgo=h).values_list(
                "tipo_evidencia_id", "clave", "referencia_id"
            )
        ],
        actores=[
            Etiqueta(clave=c, nombre=n)
            for c, n in HallazgoActor.objects.filter(hallazgo=h).values_list("actor__clave", "actor__nombre")
        ],
        temas=[
            Etiqueta(clave=c, nombre=n)
            for c, n in HallazgoTema.objects.filter(hallazgo=h).values_list(
                "tema__clave", "tema__descripcion"
            )
        ],
        municipios=sorted(h.municipios.values_list("cvegeo", flat=True)),
        rastro=rastro,
    )


@router.get(
    "/hallazgos/{hallazgo_id}",
    response={200: HallazgoDetalle, **ERRORES},
    summary="Un hallazgo con su evidencia, su base de cálculo y su rastro de reemplazos",
)
def detalle(request: HttpRequest, hallazgo_id: str = ID) -> HallazgoDetalle:
    return _detalle(campana_activa(request), hallazgo_id)


def _accion(request: HttpRequest, hallazgo_id: str, hacer: Callable[[int], str]) -> HallazgoDetalle:
    """Corre la acción en una transacción y devuelve el hallazgo que queda vigente (el id que devuelve)."""
    campana = campana_activa(request)
    try:
        with transaction.atomic():
            vigente = hacer(campana)
    except casos.NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    except HallazgoCaducado as error:
        raise HttpError(409, str(error)) from error
    except HallazgoInvalido as error:
        raise HttpError(422, str(error)) from error
    return _detalle(campana, vigente)


@router.post(
    "/hallazgos/{hallazgo_id}/revisar", response={200: HallazgoDetalle, **ERRORES}, summary="Revisar"
)
def revisar(request: HttpRequest, hallazgo_id: str = ID) -> HallazgoDetalle:
    repo, usuario = RepositorioRevisionOrm(), _usuario(request)

    def hacer(campana: int) -> str:
        casos.revisar_hallazgo(campana, hallazgo_id, repo=repo, usuario_id=usuario)
        return hallazgo_id

    return _accion(request, hallazgo_id, hacer)


@router.post(
    "/hallazgos/{hallazgo_id}/descartar", response={200: HallazgoDetalle, **ERRORES}, summary="Descartar"
)
def descartar(request: HttpRequest, hallazgo_id: str = ID) -> HallazgoDetalle:
    repo, usuario = RepositorioRevisionOrm(), _usuario(request)

    def hacer(campana: int) -> str:
        casos.descartar_hallazgo(campana, hallazgo_id, repo=repo, usuario_id=usuario)
        return hallazgo_id

    return _accion(request, hallazgo_id, hacer)


@router.post(
    "/hallazgos/{hallazgo_id}/devolver",
    response={200: HallazgoDetalle, **ERRORES},
    summary="Devolver a borradores lo revisado o descartado (C-40)",
)
def devolver(request: HttpRequest, hallazgo_id: str = ID) -> HallazgoDetalle:
    repo, usuario = RepositorioRevisionOrm(), _usuario(request)

    def hacer(campana: int) -> str:
        casos.devolver_hallazgo(campana, hallazgo_id, repo=repo, usuario_id=usuario)
        return hallazgo_id

    return _accion(request, hallazgo_id, hacer)


@router.post(
    "/hallazgos/{hallazgo_id}/corregir",
    response={200: HallazgoDetalle, **ERRORES},
    summary="Corregir: otra oración, tipo o confianza con la misma evidencia; devuelve la corrección",
)
def corregir(request: HttpRequest, datos: CorreccionEntrada, hallazgo_id: str = ID) -> HallazgoDetalle:
    repo, usuario, hoy = RepositorioRevisionOrm(), _usuario(request), timezone.localdate()
    return _accion(
        request,
        hallazgo_id,
        lambda c: casos.corregir_hallazgo(
            c,
            hallazgo_id,
            oracion=datos.oracion,
            tipo=datos.tipo,
            confianza=datos.confianza,
            repo=repo,
            usuario_id=usuario,
            hoy=hoy,
        ),
    )


@router.post(
    "/hallazgos/{hallazgo_id}/reemplazar",
    response={200: HallazgoDetalle, **ERRORES},
    summary="Reemplazar por otro hallazgo de la campaña; devuelve el sustituto",
)
def reemplazar(request: HttpRequest, datos: ReemplazoEntrada, hallazgo_id: str = ID) -> HallazgoDetalle:
    repo, usuario = RepositorioRevisionOrm(), _usuario(request)

    def hacer(campana: int) -> str:
        casos.reemplazar_hallazgo(campana, hallazgo_id, por=datos.por, repo=repo, usuario_id=usuario)
        return datos.por

    return _accion(request, hallazgo_id, hacer)
