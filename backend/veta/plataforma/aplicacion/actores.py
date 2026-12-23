"""Casos de uso del catálogo de actores, sus alianzas y su papel en una campaña (RF-G-05, RT-07).

Todo se hace desde la aplicación (panel), nunca en el código (decisión del 3 nov 2026):
- Crear, editar y retirar un actor. Retirar es poner `activo` en falso y nunca borra: los hechos pasados
  (afirmaciones, resultados de encuestas) siguen apuntando al actor.
- Sembrar desde un paquete (`sembrar_actores`): solo crea lo que falta. Un actor que el operador ya cambió o
  retiró no se toca ni se reactiva, aunque el paquete lo siga trayendo.
- Alianzas: vínculos con fecha de inicio y de fin entre actores.
- Papel de un actor en una campaña: de esa campaña, no del catálogo general. Darlo o retirarlo cambia la
  configuración de cálculo (los rivales entran en la cobertura): `al_cambiar` avisa para que se cree una
  versión nueva y se rehaga lo que depende de ella (C-21, 13 nov 2026).

Cada cambio queda en la bitácora con claves y campos, nunca con datos personales (R9).
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from veta.plataforma.dominio.actor import (
    Actor,
    ActorDuplicado,
    ActorEnUso,
    ActorInvalido,
    ActorNoEncontrado,
    PapelInvalido,
    Vinculo,
    VinculoTraslapado,
    se_traslapan,
    validar_papel,
    validar_vinculo,
)
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.puertos.actores import ActorGuardado, Papel, RepositorioActores
from veta.plataforma.puertos.operacion import Bitacora

from .eventos import Transaccion

_CAMPOS = ("nombre", "tipo", "patrones", "activo", "notas")

# (campaña, detalle) → nada: lo conecta el adaptador a `configuracion.nueva_version` (C-21).
AlCambiarPapel = Callable[[int, Mapping[str, Any]], None]


@dataclass(frozen=True)
class ResultadoSiembra:
    creados: tuple[str, ...]
    existentes: tuple[str, ...]


def _valor(actor: Actor, campo: str) -> Any:
    valor = getattr(actor, campo)
    return list(valor) if isinstance(valor, tuple) else valor


def _obtener(repo: RepositorioActores, actor_id: int) -> ActorGuardado:
    guardado = repo.por_id(actor_id)
    if guardado is None:
        raise ActorNoEncontrado(f"No existe el actor {actor_id}")
    return guardado


def crear_actor(
    actor: Actor,
    *,
    usuario_id: int | None,
    repo: RepositorioActores,
    bitacora: Bitacora,
    transaccion: Transaccion,
) -> int:
    with transaccion():
        if repo.por_clave(actor.clave) is not None:
            raise ActorDuplicado(actor.clave)
        nuevo = repo.insertar(actor)
        bitacora.registrar(
            EntradaBitacora(
                accion="alta",
                objeto_tipo="actor",
                objeto_id=nuevo,
                usuario_id=usuario_id,
                detalle={"clave": actor.clave, "tipo": actor.tipo},
            )
        )
    return nuevo


def editar_actor(
    actor_id: int,
    nuevo: Actor,
    *,
    usuario_id: int | None,
    repo: RepositorioActores,
    bitacora: Bitacora,
    transaccion: Transaccion,
) -> bool:
    """Guarda los cambios y los registra con el antes y el después. Devuelve si algo cambió."""
    with transaccion():
        actual = _obtener(repo, actor_id).actor
        if nuevo.clave != actual.clave:
            raise ActorInvalido("La clave de un actor no cambia; crea otro actor si hace falta")
        cambiados = [c for c in _CAMPOS if _valor(actual, c) != _valor(nuevo, c)]
        if not cambiados:
            return False
        if "tipo" in cambiados and repo.tiene_relaciones(actor_id):
            raise ActorInvalido("El tipo no cambia mientras el actor tenga vínculos o papeles en campañas")
        se_retira = actual.activo and not nuevo.activo
        if se_retira and repo.campanas_activas_con_candidato(actor_id):
            raise ActorEnUso(
                f"{actual.clave} es el candidato de una campaña activa: "
                "cámbiala o ciérrala antes de retirarlo"
            )
        repo.actualizar(actor_id, nuevo)
        bitacora.registrar(
            EntradaBitacora(
                accion="baja" if se_retira else "cambio",
                objeto_tipo="actor",
                objeto_id=actor_id,
                usuario_id=usuario_id,
                detalle={
                    "clave": actual.clave,
                    "antes": {c: _valor(actual, c) for c in cambiados},
                    "despues": {c: _valor(nuevo, c) for c in cambiados},
                },
            )
        )
    return True


def sembrar_actores(
    actores: Iterable[Actor],
    *,
    usuario_id: int | None,
    repo: RepositorioActores,
    bitacora: Bitacora,
    transaccion: Transaccion,
) -> ResultadoSiembra:
    """Crea los actores que faltan. Los que ya existen no se tocan (ni se reactivan)."""
    creados: list[str] = []
    existentes: list[str] = []
    with transaccion():
        for actor in actores:
            if actor.clave in creados:
                continue  # clave repetida dentro del mismo paquete: gana la primera
            if repo.por_clave(actor.clave) is not None:
                if actor.clave not in existentes:
                    existentes.append(actor.clave)
                continue
            repo.insertar(actor)
            creados.append(actor.clave)
        if creados:
            bitacora.registrar(
                EntradaBitacora(
                    accion="alta",
                    objeto_tipo="actor",
                    usuario_id=usuario_id,
                    detalle={"creados": creados, "existentes": len(existentes)},
                )
            )
    return ResultadoSiembra(tuple(creados), tuple(existentes))


def agregar_vinculo(
    vinculo: Vinculo,
    *,
    usuario_id: int | None,
    repo: RepositorioActores,
    bitacora: Bitacora,
    transaccion: Transaccion,
) -> int:
    with transaccion():
        actor = _obtener(repo, vinculo.actor_id).actor
        vinculado = _obtener(repo, vinculo.vinculado_id).actor
        validar_vinculo(vinculo, actor.tipo, vinculado.tipo)
        if any(se_traslapan(e.vinculo, vinculo) for e in repo.vinculos_de(vinculo.actor_id)):
            raise VinculoTraslapado(
                f"{actor.clave} ya es «{vinculo.tipo}» de {vinculado.clave} en fechas que se cruzan; "
                "cierra el anterior primero"
            )
        nuevo = repo.insertar_vinculo(vinculo)
        detalle: dict[str, Any] = {"actor": actor.clave, "vinculado": vinculado.clave, "tipo": vinculo.tipo}
        if vinculo.desde:
            detalle["desde"] = vinculo.desde.isoformat()
        if vinculo.hasta:
            detalle["hasta"] = vinculo.hasta.isoformat()
        bitacora.registrar(
            EntradaBitacora(
                accion="alta",
                objeto_tipo="actor_vinculo",
                objeto_id=nuevo,
                usuario_id=usuario_id,
                detalle=detalle,
            )
        )
    return nuevo


def cerrar_vinculo(
    vinculo_id: int,
    hasta: date,
    *,
    usuario_id: int | None,
    repo: RepositorioActores,
    bitacora: Bitacora,
    transaccion: Transaccion,
) -> None:
    with transaccion():
        guardado = repo.vinculo(vinculo_id)
        if guardado is None:
            raise ActorNoEncontrado(f"No existe el vínculo {vinculo_id}")
        replace(guardado.vinculo, hasta=hasta)  # valida que el fin no sea anterior al inicio
        repo.cerrar_vinculo(vinculo_id, hasta)
        bitacora.registrar(
            EntradaBitacora(
                accion="cambio",
                objeto_tipo="actor_vinculo",
                objeto_id=vinculo_id,
                usuario_id=usuario_id,
                detalle={"hasta": hasta.isoformat()},
            )
        )


def asignar_papel(
    campana_id: int,
    actor_id: int,
    rol: str,
    *,
    usuario_id: int | None,
    repo: RepositorioActores,
    bitacora: Bitacora,
    transaccion: Transaccion,
    al_cambiar: AlCambiarPapel | None = None,
) -> None:
    """Pone o reactiva el papel de un actor en la campaña (la seguridad por fila exige el contexto fijado)."""
    with transaccion():
        actor = _obtener(repo, actor_id).actor
        validar_papel(rol, actor.tipo)
        if not actor.activo:
            raise PapelInvalido(f"{actor.clave} está retirado: reactívalo antes de darle un papel")
        if rol == "candidato" and repo.candidato_de(campana_id) != actor_id:
            raise PapelInvalido("El candidato de la campaña se fija al crearla, no como papel suelto")
        if repo.papel_de(campana_id, actor_id) == Papel(rol, True):
            return
        repo.guardar_papel(campana_id, actor_id, rol, True)
        bitacora.registrar(
            EntradaBitacora(
                accion="configuracion",
                objeto_tipo="campana_actor",
                objeto_id=actor_id,
                campana_id=campana_id,
                usuario_id=usuario_id,
                detalle={"actor": actor.clave, "rol": rol, "activo": True},
            )
        )
        if al_cambiar is not None:
            al_cambiar(campana_id, {"actor": actor.clave, "rol": rol, "activo": True})


def retirar_papel(
    campana_id: int,
    actor_id: int,
    *,
    usuario_id: int | None,
    repo: RepositorioActores,
    bitacora: Bitacora,
    transaccion: Transaccion,
    al_cambiar: AlCambiarPapel | None = None,
) -> None:
    """Retira al actor de esta campaña (p. ej. un rival que ya no contiende). No toca otras campañas ni el
    catálogo general, y no borra nada."""
    with transaccion():
        actor = _obtener(repo, actor_id).actor
        papel = repo.papel_de(campana_id, actor_id)
        if papel is None:
            raise PapelInvalido(f"{actor.clave} no tiene papel en esta campaña")
        if papel.rol == "candidato":
            raise PapelInvalido("El papel de candidato no se retira; cambia el candidato de la campaña")
        if not papel.activo:
            return
        repo.guardar_papel(campana_id, actor_id, papel.rol, False)
        bitacora.registrar(
            EntradaBitacora(
                accion="baja",
                objeto_tipo="campana_actor",
                objeto_id=actor_id,
                campana_id=campana_id,
                usuario_id=usuario_id,
                detalle={"actor": actor.clave, "rol": papel.rol},
            )
        )
        if al_cambiar is not None:
            al_cambiar(campana_id, {"actor": actor.clave, "rol": papel.rol, "activo": False})
