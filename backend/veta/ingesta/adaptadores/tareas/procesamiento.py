"""Suscriptor de `fuente.version_cargada` y procesamiento de las versiones que esperaban.

El suscriptor corre dentro del despachador del outbox (ADR-015); es idempotente por versión más versión
de reglas, así que un evento entregado dos veces no repite nada.
"""

from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.procesar_version import (
    ResultadoProcesamiento,
    procesadores,
    procesar_version,
    version_de,
)
from veta.ingesta.dominio.reglas import VERSION_REGLAS

from ..orm.bronce import Version
from ..orm.plata import Carga
from ..orm.repositorio_plata import RepositorioPlataOrm


def procesar(version_id: int) -> ResultadoProcesamiento:
    return procesar_version(
        version_id,
        repo=RepositorioPlataOrm(),
        procesadores=procesadores,
        raiz_bronce=Path(settings.VETA_BRONCE_DIR),
        transaccion=transaction.atomic,
    )


def al_cargar_version(evento: EventoDominio) -> None:
    procesar(int(evento.carga["version_id"]))


@dataclass(frozen=True)
class ResumenProcesamiento:
    por_estado: dict[str, int]


def procesar_pendientes() -> ResumenProcesamiento:
    """Procesa las versiones en `recibida`: las registradas antes de existir su procesador."""
    conteo: dict[str, int] = {}
    for version_id in (
        Version.objects.filter(estado_id="recibida").order_by("pk").values_list("pk", flat=True)
    ):
        estado = procesar(version_id).estado
        conteo[estado] = conteo.get(estado, 0) + 1
    return ResumenProcesamiento(conteo)


def reprocesar_desactualizadas() -> ResumenProcesamiento:
    """Reprocesa desde bronce las versiones cuya carga es de reglas o de un procesador anteriores (E6).

    La carga anterior sigue vigente hasta que la nueva pase; lo que lee de plata cambia a la nueva.
    """
    conteo: dict[str, int] = {}
    versiones = Version.objects.filter(estado_id__in=["procesada", "cuarentena"]).order_by("pk")
    for version_id in versiones.values_list("pk", flat=True):
        estado = reprocesar_version(version_id)
        if estado not in ("al_dia", "sin_procesador"):
            conteo[estado] = conteo.get(estado, 0) + 1
    return ResumenProcesamiento(conteo)


def reprocesar_version(version_id: int) -> str:
    """Reprocesa una versión si su carga es de reglas o de un procesador anteriores (también el botón de la
    cuarentena, UI-11). `al_dia`: nada lo amerita (se corrige el esquema o llega una versión)."""
    version = Version.objects.select_related("conjunto__fuente").get(pk=version_id)
    procesador = procesadores.obtener((version.conjunto.fuente.clave, version.conjunto.nombre))
    if procesador is None:
        return "sin_procesador"
    al_dia = Carga.objects.filter(
        version_id=version.pk, regla_version=VERSION_REGLAS, procesador_version=version_de(procesador)
    ).exists()
    return "al_dia" if al_dia else procesar(version.pk).estado
