"""Adaptador ORM del puerto RepositorioActores."""

from datetime import date

from django.db.models import Q

from veta.plataforma.dominio.actor import Actor, Vinculo
from veta.plataforma.puertos.actores import ActorGuardado, Papel, VinculoGuardado

from .actor import Actor as ActorOrm
from .actor import ActorVinculo
from .campana import Campana, CampanaActor


def _actor(fila: ActorOrm) -> Actor:
    return Actor(
        clave=fila.clave,
        nombre=fila.nombre,
        tipo=fila.tipo_id,
        patrones=tuple(fila.patrones_busqueda),
        activo=fila.activo,
        notas=fila.notas,
    )


def _vinculo(fila: ActorVinculo) -> Vinculo:
    return Vinculo(fila.actor_id, fila.vinculado_id, fila.tipo_id, fila.desde, fila.hasta)


class RepositorioActoresOrm:
    def todos(self) -> list[ActorGuardado]:
        return [ActorGuardado(f.pk, _actor(f)) for f in ActorOrm.objects.order_by("pk")]

    def por_clave(self, clave: str) -> ActorGuardado | None:
        fila = ActorOrm.objects.filter(clave=clave).first()
        return ActorGuardado(fila.pk, _actor(fila)) if fila else None

    def por_id(self, actor_id: int) -> ActorGuardado | None:
        fila = ActorOrm.objects.filter(pk=actor_id).first()
        return ActorGuardado(fila.pk, _actor(fila)) if fila else None

    def insertar(self, actor: Actor) -> int:
        return ActorOrm.objects.create(
            clave=actor.clave,
            nombre=actor.nombre,
            tipo_id=actor.tipo,
            patrones_busqueda=list(actor.patrones),
            activo=actor.activo,
            notas=actor.notas,
        ).pk

    def actualizar(self, actor_id: int, actor: Actor) -> None:
        ActorOrm.objects.filter(pk=actor_id).update(
            nombre=actor.nombre,
            tipo_id=actor.tipo,
            patrones_busqueda=list(actor.patrones),
            activo=actor.activo,
            notas=actor.notas,
        )

    def campanas_activas_con_candidato(self, actor_id: int) -> list[int]:
        # La seguridad por fila limita esto a las campañas que el usuario puede ver.
        return list(
            Campana.objects.filter(candidato_actor_id=actor_id, estado_id="activa").values_list(
                "pk", flat=True
            )
        )

    def tiene_relaciones(self, actor_id: int) -> bool:
        return (
            ActorVinculo.objects.filter(Q(actor_id=actor_id) | Q(vinculado_id=actor_id)).exists()
            or CampanaActor.objects.filter(actor_id=actor_id).exists()
        )

    def vinculos_de(self, actor_id: int) -> list[VinculoGuardado]:
        return [VinculoGuardado(f.pk, _vinculo(f)) for f in ActorVinculo.objects.filter(actor_id=actor_id)]

    def vinculo(self, vinculo_id: int) -> VinculoGuardado | None:
        fila = ActorVinculo.objects.filter(pk=vinculo_id).first()
        return VinculoGuardado(fila.pk, _vinculo(fila)) if fila else None

    def insertar_vinculo(self, vinculo: Vinculo) -> int:
        return ActorVinculo.objects.create(
            actor_id=vinculo.actor_id,
            vinculado_id=vinculo.vinculado_id,
            tipo_id=vinculo.tipo,
            desde=vinculo.desde,
            hasta=vinculo.hasta,
        ).pk

    def cerrar_vinculo(self, vinculo_id: int, hasta: date) -> None:
        ActorVinculo.objects.filter(pk=vinculo_id).update(hasta=hasta)

    def papel_de(self, campana_id: int, actor_id: int) -> Papel | None:
        fila = CampanaActor.objects.filter(campana_id=campana_id, actor_id=actor_id).first()
        return Papel(fila.rol_id, fila.activo) if fila else None

    def candidato_de(self, campana_id: int) -> int | None:
        return Campana.objects.filter(pk=campana_id).values_list("candidato_actor_id", flat=True).first()

    def guardar_papel(self, campana_id: int, actor_id: int, rol: str, activo: bool) -> None:
        CampanaActor.objects.update_or_create(
            campana_id=campana_id, actor_id=actor_id, defaults={"rol_id": rol, "activo": activo}
        )
