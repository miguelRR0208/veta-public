"""Suscriptores que rehacen la cobertura por campaña (ADR-030; E4).

- `gira.eventos_importados` (el paquete del discurso ya dejó documentos, afirmaciones y eventos): se rehace
  en las campañas activas de quien subió el paquete, en su contexto (ADR-025: un proceso sin usuario no
  recorre todas las campañas).
- `campana.configuracion_cambiada`: se rehace en esa campaña si el evento trae la versión vigente.
- E11: `discurso.afirmacion_aprobada`, `discurso.lote_terminado` y `gira.visita_registrada`: se rehace en las
  campañas activas de quien aprobó, terminó o registró, en su contexto.

Rehacer con los mismos datos no escribe ni avisa: los suscriptores son idempotentes.
"""

from datetime import date

from veta.compartido.eventos import EventoDominio
from veta.gira.aplicacion.cobertura import actualizar_cobertura
from veta.ingesta.aplicacion import paquetes
from veta.plataforma.aplicacion import destinos, seguridad

from ..orm.cobertura import RepositorioCoberturaOrm


def al_importar_eventos(evento: EventoDominio) -> None:
    if evento.carga.get("estado") == "detenida":
        return
    usuario = paquetes.usuario_que_registro(int(evento.carga["version_id"]))
    if usuario is None:
        return
    for campana_id in destinos.campanas_activas_de(usuario):
        with seguridad.con_contexto(usuario, [campana_id]):
            actualizar_cobertura(campana_id, repo=RepositorioCoberturaOrm())


def al_actuar_un_usuario(evento: EventoDominio) -> None:
    usuario = evento.carga.get("usuario_id")
    if usuario is None:
        return
    for campana_id in destinos.campanas_activas_de(int(usuario)):
        with seguridad.con_contexto(int(usuario), [campana_id]):
            actualizar_cobertura(campana_id, repo=RepositorioCoberturaOrm())


def al_cambiar_configuracion(evento: EventoDominio) -> None:
    campana_id = int(evento.carga["campana_id"])
    with seguridad.con_contexto(None, [campana_id]):
        actualizar_cobertura(
            campana_id,
            repo=RepositorioCoberturaOrm(),
            parametros_id_evento=int(evento.carga["parametros_id"]),
        )


def rehacer_coberturas(hoy: date | None = None) -> list[int]:
    """Tarea nocturna (decisión del 5 nov): las campañas que no subieron el paquete también se ponen al día.
    Cada campaña activa se rehace en el contexto de uno de sus miembros (ADR-025); si nada cambió, la
    huella o la clave de idempotencia evitan escribir."""
    hechas: list[int] = []
    for campana_id, usuario in destinos.campanas_activas_con_miembro().items():
        with seguridad.con_contexto(usuario, [campana_id]):
            actualizar_cobertura(campana_id, repo=RepositorioCoberturaOrm(), hoy=hoy)
        hechas.append(campana_id)
    return hechas
