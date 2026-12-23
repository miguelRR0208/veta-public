"""Ruta del visor de evidencia: abre un hecho hasta su documento, su párrafo o su minuto (UI-04, UI-10).

Exige sesión con segundo factor (lo pone la API). Cualquier evidencia (de una ficha, de un hallazgo) se abre
por aquí: el fragmento citado con un vecino a cada lado, el documento con su medio (propio o no, R8) y la URL
original. Los hechos son públicos y compartidos: no dependen de la campaña. L-14: el texto se muestra para uso
interno; no se republica.
"""

from datetime import date

from django.http import HttpRequest
from ninja import Path, Router, Schema
from ninja.errors import HttpError

from veta.hallazgos.aplicacion import evidencia as casos

router = Router(tags=["hallazgos"])
NO_ENCONTRADO = {404: dict[str, str]}


class ActorEvidencia(Schema):
    clave: str
    nombre: str
    tipo: str


class DocumentoEvidencia(Schema):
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


class FragmentoEvidencia(Schema):
    localizador: str
    texto: str
    dudoso: bool
    destacado: bool


class DatoEvidencia(Schema):
    clave: str
    valor: str | None


class RelacionadaEvidencia(Schema):
    tipo: str
    clave: str


class EvidenciaSalida(Schema):
    tipo: str
    clave: str
    resumen: str
    vigente: bool
    fecha: date | None
    actor: ActorEvidencia | None
    datos: list[DatoEvidencia]
    documento: DocumentoEvidencia | None
    localizador: str | None
    contexto: list[FragmentoEvidencia]
    relacionadas: list[RelacionadaEvidencia]
    fuente_url: str | None
    estado_verificacion: str | None


@router.get(
    "/evidencia/{tipo}/{clave}",
    response={200: EvidenciaSalida, **NO_ENCONTRADO},
    summary="Abre una evidencia hasta su documento, su párrafo o su minuto",
)
def evidencia(
    request: HttpRequest, tipo: str = Path(..., max_length=60), clave: str = Path(..., max_length=200)
) -> EvidenciaSalida:
    try:
        e = casos.abrir_evidencia(tipo, clave)
    except casos.NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    return EvidenciaSalida(
        tipo=e.tipo,
        clave=e.clave,
        resumen=e.resumen,
        vigente=e.vigente,
        fecha=e.fecha,
        actor=None
        if e.actor is None
        else ActorEvidencia(clave=e.actor.clave, nombre=e.actor.nombre, tipo=e.actor.tipo),
        datos=[DatoEvidencia(clave=k, valor=v) for k, v in e.datos],
        documento=None
        if e.documento is None
        else DocumentoEvidencia(
            doc_id=e.documento.doc_id,
            tipo=e.documento.tipo,
            titulo=e.documento.titulo,
            fecha=e.documento.fecha,
            fecha_dudosa=e.documento.fecha_dudosa,
            url=e.documento.url,
            formato=e.documento.formato,
            medio=e.documento.medio,
            medio_propio=e.documento.medio_propio,
            texto_disponible=e.documento.texto_disponible,
        ),
        localizador=e.localizador,
        contexto=[
            FragmentoEvidencia(
                localizador=f.localizador, texto=f.texto, dudoso=f.dudoso, destacado=f.destacado
            )
            for f in e.contexto
        ],
        relacionadas=[RelacionadaEvidencia(tipo=t, clave=c) for t, c in e.relacionadas],
        fuente_url=e.fuente_url,
        estado_verificacion=e.estado_verificacion,
    )
