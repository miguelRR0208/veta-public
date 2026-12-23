"""Repositorio de actores falso para las pruebas de unidad (imita lo que garantiza la base)."""

from datetime import date

from veta.plataforma.dominio.actor import Actor, Vinculo
from veta.plataforma.puertos.actores import ActorGuardado, Papel, VinculoGuardado


class RepoActoresFalso:
    def __init__(self) -> None:
        self.actores: dict[int, Actor] = {}
        self.vinculos: dict[int, Vinculo] = {}
        self.papeles: dict[tuple[int, int], Papel] = {}
        self.candidatos: dict[int, int] = {}  # campana_id -> actor_id
        self.campanas_activas_de: dict[
            int, list[int]
        ] = {}  # actor_id -> campañas activas con él de candidato
        self._siguiente = 0

    def _id(self) -> int:
        self._siguiente += 1
        return self._siguiente

    def todos(self) -> list[ActorGuardado]:
        return [ActorGuardado(i, a) for i, a in self.actores.items()]

    def por_clave(self, clave: str) -> ActorGuardado | None:
        return next((ActorGuardado(i, a) for i, a in self.actores.items() if a.clave == clave), None)

    def por_id(self, actor_id: int) -> ActorGuardado | None:
        return ActorGuardado(actor_id, self.actores[actor_id]) if actor_id in self.actores else None

    def insertar(self, actor: Actor) -> int:
        nuevo = self._id()
        self.actores[nuevo] = actor
        return nuevo

    def actualizar(self, actor_id: int, actor: Actor) -> None:
        self.actores[actor_id] = actor

    def campanas_activas_con_candidato(self, actor_id: int) -> list[int]:
        return self.campanas_activas_de.get(actor_id, [])

    def tiene_relaciones(self, actor_id: int) -> bool:
        return any(actor_id in (v.actor_id, v.vinculado_id) for v in self.vinculos.values()) or any(
            a == actor_id for (_, a) in self.papeles
        )

    def vinculos_de(self, actor_id: int) -> list[VinculoGuardado]:
        return [VinculoGuardado(i, v) for i, v in self.vinculos.items() if v.actor_id == actor_id]

    def vinculo(self, vinculo_id: int) -> VinculoGuardado | None:
        return VinculoGuardado(vinculo_id, self.vinculos[vinculo_id]) if vinculo_id in self.vinculos else None

    def insertar_vinculo(self, vinculo: Vinculo) -> int:
        nuevo = self._id()
        self.vinculos[nuevo] = vinculo
        return nuevo

    def cerrar_vinculo(self, vinculo_id: int, hasta: date) -> None:
        v = self.vinculos[vinculo_id]
        self.vinculos[vinculo_id] = Vinculo(v.actor_id, v.vinculado_id, v.tipo, v.desde, hasta)

    def papel_de(self, campana_id: int, actor_id: int) -> Papel | None:
        return self.papeles.get((campana_id, actor_id))

    def candidato_de(self, campana_id: int) -> int | None:
        return self.candidatos.get(campana_id)

    def guardar_papel(self, campana_id: int, actor_id: int, rol: str, activo: bool) -> None:
        self.papeles[(campana_id, actor_id)] = Papel(rol, activo)
