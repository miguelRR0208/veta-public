"""Suscriptor de `discurso.documentos_importados`: importa los eventos del paquete.

Corre dentro del despachador del outbox (ADR-015) y es idempotente: una versión ya importada con estas
reglas no se repite, así que un evento entregado dos veces no hace nada.
"""

from django.conf import settings
from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.gira.aplicacion.importar_eventos import Piezas, ResultadoImportacion, importar_eventos
from veta.ingesta.aplicacion import cargas_externas, paquetes
from veta.plataforma.aplicacion import catalogo_actores, operacion

from ..orm.repositorio_eventos import RepositorioEventosOrm


def piezas_reales() -> Piezas:
    return Piezas(
        carga_existente=cargas_externas.carga_existente,
        leer_paquete=paquetes.leer_paquete,
        catalogo=catalogo_actores.catalogo,
        registrar_carga=lambda version_id, regla, **datos: cargas_externas.registrar_carga_externa(
            version_id, regla, transaccion=transaction.atomic, **datos
        ),
        publicar=operacion.publicar,
        repo=RepositorioEventosOrm(),
    )


def importar(version_id: int) -> ResultadoImportacion:
    return importar_eventos(
        version_id,
        entidades=tuple(settings.VETA_ENTIDADES),
        piezas=piezas_reales(),
        transaccion=transaction.atomic,
    )


def al_importar_documentos(evento: EventoDominio) -> None:
    importar(int(evento.carga["version_id"]))
