"""Suscriptores del recálculo por campaña (E4; ADR-015, ADR-030).

- `campana.configuracion_cambiada` y `gira.cobertura_actualizada` traen la campaña: se recalcula en su
  contexto de seguridad (sin usuario).
- Los datos públicos nuevos (electoral, lista nominal, indicadores) se recalculan en las campañas activas de
  quien subió el paquete, en su contexto (ADR-025: un proceso sin usuario no recorre todas las campañas).

La clave de idempotencia del recálculo evita repetir trabajo si un evento llega dos veces.

E5 (decisión AF): «lo que destaca» se rehace en los mismos momentos, antes del recálculo y aparte de él
(no necesita candidato ni alianzas; es barato y no lleva clave de idempotencia).
"""

from datetime import date

from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion import paquetes
from veta.plataforma.aplicacion import destinos, seguridad
from veta.territorial.aplicacion.destacados import recalcular_destacados
from veta.territorial.aplicacion.recalcular_campana import recalcular

from ..orm.repositorio_destacados import RepositorioDestacadosOrm
from ..orm.repositorio_recalculo import RepositorioRecalculoOrm


def recalcular_campanas_del_paquete(version_id: int) -> list[int]:
    usuario = paquetes.usuario_que_registro(version_id)
    if usuario is None:
        return []
    campanas = destinos.campanas_activas_de(usuario)
    for campana_id in campanas:
        with seguridad.con_contexto(usuario, [campana_id]):
            recalcular_destacados(campana_id, repo=RepositorioDestacadosOrm())
            recalcular(campana_id, repo=RepositorioRecalculoOrm())
    return campanas


def al_cambiar_configuracion(evento: EventoDominio) -> None:
    campana_id = int(evento.carga["campana_id"])
    with seguridad.con_contexto(None, [campana_id]):
        recalcular_destacados(campana_id, repo=RepositorioDestacadosOrm())
        recalcular(
            campana_id,
            repo=RepositorioRecalculoOrm(),
            parametros_id_evento=int(evento.carga["parametros_id"]),
        )


def al_actualizar_cobertura(evento: EventoDominio) -> None:
    campana_id = int(evento.carga["campana_id"])
    with seguridad.con_contexto(None, [campana_id]):
        recalcular(campana_id, repo=RepositorioRecalculoOrm())


def al_actualizar_lista_nominal(evento: EventoDominio) -> None:
    recalcular_campanas_del_paquete(int(evento.carga["version_id"]))


def recalcular_todas(hoy: date | None = None) -> list[int]:
    """Tarea nocturna (decisión del 5 nov): las campañas que no subieron el paquete también se ponen al día.
    Cada campaña activa se rehace en el contexto de uno de sus miembros (ADR-025); si nada cambió, la
    huella o la clave de idempotencia evitan escribir."""
    hechas: list[int] = []
    for campana_id, usuario in destinos.campanas_activas_con_miembro().items():
        # Una transacción por campaña: el recálculo publica `territorial.prioridad_actualizada` (E11).
        with seguridad.con_contexto(usuario, [campana_id]), transaction.atomic():
            recalcular_destacados(campana_id, repo=RepositorioDestacadosOrm())
            recalcular(campana_id, repo=RepositorioRecalculoOrm(), hoy=hoy)
        hechas.append(campana_id)
    return hechas
