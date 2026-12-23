"""Suscriptor de `discurso.inconsistencia_marcada` (E8, sesión 5): el operador marcó en el panel de entorno
dos afirmaciones que se contradicen o una afirmación contra el registro oficial; aquí nace el hallazgo
`inconsistencia` en borrador en las campañas activas de quien marcó. Idempotente: la misma evidencia no se
duplica en una campaña."""

from datetime import date
from typing import Any

from django.utils import timezone

from veta.compartido.eventos import EventoDominio
from veta.hallazgos.aplicacion import marcas


def _dicho(x: dict[str, Any]) -> marcas.Dicho:
    return marcas.Dicho(
        x["afirmacion_id"], int(x["pk"]), int(x["actor_id"]), x["actor"], date.fromisoformat(x["fecha"]),
        x["texto"], bool(x["verificado"]),
    )  # fmt: skip


def _registro(x: dict[str, Any]) -> marcas.Registro:
    return marcas.Registro(
        x["registro_id"], int(x["pk"]), int(x["actor_id"]), date.fromisoformat(x["fecha"]), x["tipo"],
        x["descripcion"], x["sentido_voto"], bool(x["verificado"]),
    )  # fmt: skip


def al_marcar_inconsistencia(evento: EventoDominio) -> None:
    c = evento.carga
    usuario = c.get("usuario_id")
    if usuario is None:
        return
    dichos = [_dicho(x) for x in c["dichos"]]
    hoy = timezone.localdate()
    if c["tipo"] == "posturas":
        marcas.marcar_posturas(dichos[0], dichos[1], usuario_id=int(usuario), hoy=hoy)
    else:
        registros = [_registro(x) for x in c["registros"]]
        marcas.marcar_contra_registro(dichos[0], registros, usuario_id=int(usuario), hoy=hoy)
