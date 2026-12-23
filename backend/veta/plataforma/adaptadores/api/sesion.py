"""Rutas de sesión: quién es el operador, sus campañas y la campaña activa (RT-05: siempre visible)."""

from django.http import HttpRequest
from ninja import Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from veta.plataforma.adaptadores.orm.campanas_repo import LectorCampanasOrm, RepositorioCampanasOrm
from veta.plataforma.adaptadores.orm.operacion_repos import BitacoraRepo
from veta.plataforma.adaptadores.orm.seguridad import fijar_contexto
from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA
from veta.plataforma.adaptadores.web.usuario import id_de_usuario
from veta.plataforma.aplicacion.campanas import elegir_campana_activa
from veta.plataforma.aplicacion.sesion import DatosSesion, datos_de_sesion
from veta.plataforma.dominio.campana import ResumenCampana, SinAccesoACampana

ID_MAXIMO = 2**63 - 1  # bigint de PostgreSQL

router = Router(tags=["sesión"])


class UsuarioSalida(Schema):
    id: int
    nombre_usuario: str


class CampanaSalida(Schema):
    id: int
    nombre: str
    cargo: str
    cve_ent: str
    anio: int
    etapa: str
    estado: str
    candidato: str | None = None  # clave del actor candidato de la campaña


class SesionSalida(Schema):
    usuario: UsuarioSalida
    campana_activa: CampanaSalida | None
    campanas: list[CampanaSalida]


class ElegirCampanaEntrada(Schema):
    campana_id: int = Field(gt=0, le=ID_MAXIMO)


def _campana(c: ResumenCampana) -> CampanaSalida:
    return CampanaSalida(
        id=c.id,
        nombre=c.nombre,
        cargo=c.cargo,
        cve_ent=c.cve_ent,
        anio=c.anio,
        etapa=c.etapa,
        estado=c.estado,
        candidato=c.candidato,
    )


def _salida(d: DatosSesion) -> SesionSalida:
    return SesionSalida(
        usuario=UsuarioSalida(id=d.usuario_id, nombre_usuario=d.nombre_usuario),
        campana_activa=_campana(d.campana_activa) if d.campana_activa else None,
        campanas=[_campana(c) for c in d.campanas],
    )


def _sesion(request: HttpRequest, activa: int | None) -> SesionSalida:
    return _salida(
        datos_de_sesion(
            usuario_id=id_de_usuario(request),
            nombre_usuario=request.user.get_username(),
            campana_activa_id=activa,
            lector=LectorCampanasOrm(),
        )
    )


@router.get("/sesion", response=SesionSalida, summary="Usuario, sus campañas y la campaña activa")
def obtener_sesion(request: HttpRequest) -> SesionSalida:
    contexto = getattr(request, "campanas_contexto", [])
    return _sesion(request, contexto[0] if contexto else None)


@router.post(
    "/sesion/campana-activa",
    response={200: SesionSalida, 403: dict[str, str]},
    summary="Elegir la campaña activa (solo miembros activos)",
)
def elegir_activa(request: HttpRequest, datos: ElegirCampanaEntrada) -> SesionSalida:
    try:
        elegir_campana_activa(
            id_de_usuario(request),
            datos.campana_id,
            repo=RepositorioCampanasOrm(),
            bitacora=BitacoraRepo(),
            fijar_contexto=fijar_contexto,
        )
    except SinAccesoACampana as error:
        raise HttpError(403, "No tienes acceso a esa campaña") from error
    request.session[CLAVE_SESION_CAMPANA] = datos.campana_id
    return _sesion(request, datos.campana_id)
