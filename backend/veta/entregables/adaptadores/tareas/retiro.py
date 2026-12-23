"""Retiro de fuentes en entregables (E6, sesión 3; RT-16): una exportación que imprimió datos de una fuente
retirada se borra (registro y archivo), en el contexto de seguridad de su campaña. La bitácora de su
generación queda."""

from collections.abc import Sequence

from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion import linaje
from veta.plataforma.aplicacion import destinos, seguridad

from ..almacen import AlmacenArchivos
from ..orm.exportacion import Exportacion

DESTINO = "operacion.exportacion"


def contar_por_version(version_ids: Sequence[int]) -> dict[str, int]:
    return {DESTINO: len(linaje.destinos_de_versiones(version_ids, DESTINO).get(DESTINO, []))}


def al_retirar_fuente(evento: EventoDominio) -> None:
    version_ids = [int(v) for v in evento.carga["version_ids"]]
    ids = linaje.destinos_de_versiones(version_ids, DESTINO).get(DESTINO, [])
    if not ids:
        return
    almacen = AlmacenArchivos()
    for campana_id, usuario in destinos.campanas_activas_con_miembro().items():
        with seguridad.con_contexto(usuario, [campana_id]), transaction.atomic():
            for e in Exportacion.objects.filter(pk__in=ids, campana_id=campana_id):
                if e.ruta:
                    almacen.borrar(e.ruta)
                e.delete()
    linaje.quitar_linaje(DESTINO, ids)
