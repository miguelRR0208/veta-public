"""Casos de uso de campaña: crear (con exclusividad) y elegir la campaña activa (RF-G-01, RT-05, RT-07).

Crear: la seguridad por fila solo deja escribir la campaña del contexto, así que se valida, se reserva el
id, se fija el contexto con él y luego se inserta. El operador que la crea queda como miembro y el alta
va a la bitácora, todo en una transacción. El contexto queda fijado con la campaña nueva hasta que esa
transacción termina.

Desde E2 toda campaña nueva necesita un candidato (actor contendiente activo) y un partido o coalición (actor
partido_coalicion activo) del catálogo de actores. El candidato queda también como su papel en la campaña.
"""

from dataclasses import replace
from typing import Any

from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.dominio.campana import Campana, CampanaInvalida, SinAccesoACampana, puede_activar
from veta.plataforma.puertos.actores import RepositorioActores
from veta.plataforma.puertos.campanas import FijarContexto, RepositorioCampanas
from veta.plataforma.puertos.operacion import Bitacora

from .eventos import Transaccion


def _actor_activo(actores: RepositorioActores, actor_id: int, esperado: str, quien: str) -> str:
    """Clave del actor si existe, está activo y es del tipo esperado."""
    guardado = actores.por_id(actor_id)
    if guardado is None:
        raise CampanaInvalida(f"El {quien} no existe en el catálogo de actores")
    actor = guardado.actor
    if actor.tipo != esperado:
        etiqueta = "contendiente" if esperado == "contendiente" else "partido o coalición"
        raise CampanaInvalida(f"El {quien} debe ser un actor {etiqueta}, no {actor.tipo}")
    if not actor.activo:
        raise CampanaInvalida(f"El {quien} ({actor.clave}) está retirado del catálogo de actores")
    return actor.clave


def crear_campana(
    datos: dict[str, Any],
    *,
    operador_id: int,
    repo: RepositorioCampanas,
    actores: RepositorioActores,
    bitacora: Bitacora,
    fijar_contexto: FijarContexto,
    transaccion: Transaccion,
) -> int:
    borrador = Campana(id=None, **datos)  # valida antes de tocar la base
    if borrador.candidato_actor_id is None or borrador.partido_actor_id is None:
        raise CampanaInvalida("La campaña necesita candidato y partido (o coalición) del catálogo de actores")
    candidato = _actor_activo(actores, borrador.candidato_actor_id, "contendiente", "candidato")
    partido = _actor_activo(actores, borrador.partido_actor_id, "partido_coalicion", "partido")
    with transaccion():
        nuevo_id = repo.reservar_id()
        fijar_contexto(operador_id, [nuevo_id])
        repo.insertar(replace(borrador, id=nuevo_id))
        repo.agregar_miembro(nuevo_id, operador_id, "operador")
        actores.guardar_papel(nuevo_id, borrador.candidato_actor_id, "candidato", True)
        bitacora.registrar(
            EntradaBitacora(
                accion="alta",
                objeto_tipo="campana",
                objeto_id=nuevo_id,
                campana_id=nuevo_id,
                usuario_id=operador_id,
                detalle={
                    "nombre": borrador.nombre,
                    "cargo": borrador.eleccion.cargo,
                    "cve_ent": borrador.eleccion.cve_ent,
                    "anio": borrador.eleccion.anio,
                    "candidato": candidato,
                    "partido": partido,
                },
            )
        )
    return nuevo_id


def elegir_campana_activa(
    usuario_id: int,
    campana_id: int,
    *,
    repo: RepositorioCampanas,
    bitacora: Bitacora,
    fijar_contexto: FijarContexto,
) -> int:
    """Comprueba que el usuario puede activar la campaña, fija el contexto con ella y deja el acceso en la
    bitácora (dentro de la transacción en curso). Guardarla en la sesión es trabajo del adaptador."""
    if not puede_activar(repo.membresia(usuario_id, campana_id)):
        raise SinAccesoACampana(f"El usuario no puede activar la campaña {campana_id}")
    fijar_contexto(usuario_id, [campana_id])
    bitacora.registrar(
        EntradaBitacora(
            accion="acceso",
            objeto_tipo="campana",
            objeto_id=campana_id,
            campana_id=campana_id,
            usuario_id=usuario_id,
        )
    )
    return campana_id
