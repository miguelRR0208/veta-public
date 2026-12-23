"""Ruta de entorno para la ficha: lo que se dice de un municipio (UI-04, RF-M1-02).

Exige sesión con segundo factor (lo pone la API). Son conteos de afirmaciones que **mencionan** el municipio
(R11): no es una encuesta ni mide cuánto se habló de él frente a otros lugares (R10). Los medios propios del
aspirante van marcados y se cuentan aparte (R8): nunca son cobertura independiente. Sin comentarios ni
perfiles de personas (R5): solo actores públicos del catálogo.
"""

from datetime import date

from django.http import HttpRequest
from ninja import Path, Router, Schema

from veta.entorno.aplicacion import evidencia as consultas
from veta.entorno.puertos.evidencia import (
    ActorConteo,
    ActorLeido,
    AfirmacionLeida,
    DiscursoMunicipio,
    DocumentoLeido,
    TemaConteo,
)

router = Router(tags=["entorno"])


class ActorDiscurso(Schema):
    clave: str
    nombre: str
    tipo: str


class DocumentoDiscurso(Schema):
    doc_id: str
    tipo: str
    titulo: str
    fecha: date
    fecha_dudosa: bool
    url: str
    formato: str
    medio: str
    medio_propio: bool
    texto_disponible: bool


class ActorConteoSalida(Schema):
    actor: ActorDiscurso
    afirmaciones: int
    en_medio_propio: int
    documentos: int


class TemaConteoSalida(Schema):
    clave: str
    descripcion: str
    afirmaciones: int
    actores: list[ActorConteoSalida]


class AfirmacionSalida(Schema):
    afirmacion_id: str
    actor: ActorDiscurso
    tema: str
    tipo: str
    forma: str
    texto: str
    localizador: str
    estado_verificacion: str
    documento: DocumentoDiscurso


class DiscursoSalida(Schema):
    cvegeo: str
    afirmaciones: int
    documentos: int
    actores: int
    en_medio_propio: int
    primera_fecha: date | None
    ultima_fecha: date | None
    temas: list[TemaConteoSalida]
    recientes: list[AfirmacionSalida]


def _actor(a: ActorLeido) -> ActorDiscurso:
    return ActorDiscurso(clave=a.clave, nombre=a.nombre, tipo=a.tipo)


def _documento(d: DocumentoLeido) -> DocumentoDiscurso:
    return DocumentoDiscurso(
        doc_id=d.doc_id,
        tipo=d.tipo,
        titulo=d.titulo,
        fecha=d.fecha,
        fecha_dudosa=d.fecha_dudosa,
        url=d.url,
        formato=d.formato,
        medio=d.medio,
        medio_propio=d.medio_propio,
        texto_disponible=d.texto_disponible,
    )


def _conteo(c: ActorConteo) -> ActorConteoSalida:
    return ActorConteoSalida(
        actor=_actor(c.actor),
        afirmaciones=c.afirmaciones,
        en_medio_propio=c.en_medio_propio,
        documentos=c.documentos,
    )


def _tema(t: TemaConteo) -> TemaConteoSalida:
    return TemaConteoSalida(
        clave=t.clave,
        descripcion=t.descripcion,
        afirmaciones=t.afirmaciones,
        actores=[_conteo(c) for c in t.actores],
    )


def _afirmacion(a: AfirmacionLeida) -> AfirmacionSalida:
    return AfirmacionSalida(
        afirmacion_id=a.afirmacion_id,
        actor=_actor(a.actor),
        tema=a.tema,
        tipo=a.tipo,
        forma=a.forma,
        texto=a.texto,
        localizador=a.localizador,
        estado_verificacion=a.estado_verificacion,
        documento=_documento(a.documento),
    )


def _salida(d: DiscursoMunicipio) -> DiscursoSalida:
    return DiscursoSalida(
        cvegeo=d.cvegeo,
        afirmaciones=d.afirmaciones,
        documentos=d.documentos,
        actores=d.actores,
        en_medio_propio=d.en_medio_propio,
        primera_fecha=d.primera_fecha,
        ultima_fecha=d.ultima_fecha,
        temas=[_tema(t) for t in d.temas],
        recientes=[_afirmacion(a) for a in d.recientes],
    )


@router.get(
    "/ficha/{cvegeo}/discurso",
    response=DiscursoSalida,
    summary="Lo que se dice de un municipio: conteos por tema y actor, y las afirmaciones más recientes",
)
def discurso(request: HttpRequest, cvegeo: str = Path(..., pattern=r"^\d{5}$")) -> DiscursoSalida:
    return _salida(consultas.discurso_del_municipio(cvegeo))
