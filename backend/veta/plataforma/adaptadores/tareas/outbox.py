"""Tarea de Django-Q2 que despacha el outbox (ADR-015). Se programa cada minuto con `programar_tareas`.

Cada evento se entrega en su propia transacción; si un suscriptor necesita datos de una campaña, fija su
propio contexto de seguridad con la campaña que trae la carga del evento.
"""

from django.db import transaction

from veta.plataforma.adaptadores.orm.operacion_repos import AvisosRepo, OutboxRepo, RelojSistema
from veta.plataforma.adaptadores.registro.contexto import con_id_tarea
from veta.plataforma.aplicacion.eventos import (
    RegistroSuscriptores,
    ResumenDespacho,
    despachar_pendientes,
    suscriptores,
)
from veta.plataforma.dominio.outbox import MAX_INTENTOS


@con_id_tarea("despachar_outbox")
def despachar_outbox(
    registro: RegistroSuscriptores | None = None, max_intentos: int = MAX_INTENTOS, limite: int = 100
) -> ResumenDespacho:
    return despachar_pendientes(
        OutboxRepo(),
        registro or suscriptores,
        AvisosRepo(),
        RelojSistema(),
        limite=limite,
        max_intentos=max_intentos,
        transaccion=transaction.atomic,
    )
