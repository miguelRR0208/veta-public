"""Ruta de gira para la ficha: visitas registradas en un municipio (UI-04, RF-M2-01).

Exige sesión con segundo factor (lo pone la API). El historial se reconstruye de fuentes públicas, no de una
agenda privada. Cuando la fecha es la de la nota o el video que informa del evento y no la del evento mismo,
`fecha_es_publicacion` lo dice y la interfaz debe rotularlo (R11). Los medios propios van marcados (R8) y
«con quién» solo trae actores del catálogo (R4, R5).
"""

from datetime import date

from django.http import HttpRequest
from ninja import Path, Router, Schema

from veta.gira.aplicacion import lectura as consultas
from veta.gira.puertos.lectura import ActorEvento, ActorVisitas, VisitaLeida, VisitasMunicipio

router = Router(tags=["gira"])


class ActorVisita(Schema):
    clave: str
    nombre: str
    tipo: str


class ActorVisitasSalida(Schema):
    actor: ActorVisita
    visitas: int


class VisitaSalida(Schema):
    evento_id: str
    actor: ActorVisita
    fecha: date
    fecha_es_publicacion: bool
    tipo: str
    localidad: str | None
    con_quien: list[str]
    doc_id: str
    documento_titulo: str | None
    documento_url: str | None
    medio: str | None
    medio_propio: bool


class VisitasSalida(Schema):
    cvegeo: str
    total: int
    con_fecha_del_evento: int
    con_fecha_de_publicacion: int
    primera_fecha: date | None
    ultima_fecha: date | None
    por_actor: list[ActorVisitasSalida]
    visitas: list[VisitaSalida]


def _actor(a: ActorEvento) -> ActorVisita:
    return ActorVisita(clave=a.clave, nombre=a.nombre, tipo=a.tipo)


def _por_actor(a: ActorVisitas) -> ActorVisitasSalida:
    return ActorVisitasSalida(actor=_actor(a.actor), visitas=a.visitas)


def _visita(v: VisitaLeida) -> VisitaSalida:
    return VisitaSalida(
        evento_id=v.evento_id,
        actor=_actor(v.actor),
        fecha=v.fecha,
        fecha_es_publicacion=v.fecha_es_publicacion,
        tipo=v.tipo,
        localidad=v.localidad,
        con_quien=list(v.con_quien),
        doc_id=v.doc_id,
        documento_titulo=v.documento_titulo,
        documento_url=v.documento_url,
        medio=v.medio,
        medio_propio=v.medio_propio,
    )


def _salida(v: VisitasMunicipio) -> VisitasSalida:
    return VisitasSalida(
        cvegeo=v.cvegeo,
        total=v.total,
        con_fecha_del_evento=v.con_fecha_del_evento,
        con_fecha_de_publicacion=v.con_fecha_de_publicacion,
        primera_fecha=v.primera_fecha,
        ultima_fecha=v.ultima_fecha,
        por_actor=[_por_actor(a) for a in v.por_actor],
        visitas=[_visita(x) for x in v.visitas],
    )


@router.get(
    "/ficha/{cvegeo}/visitas",
    response=VisitasSalida,
    summary="Visitas registradas en un municipio, de la más reciente a la más antigua",
)
def visitas(request: HttpRequest, cvegeo: str = Path(..., pattern=r"^\d{5}$")) -> VisitasSalida:
    return _salida(consultas.visitas_del_municipio(cvegeo))
