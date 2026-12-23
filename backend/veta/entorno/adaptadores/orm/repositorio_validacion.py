"""Repositorio ORM de la validación de afirmaciones (E10 sesión 5)."""

from collections.abc import Sequence

from django.apps import apps
from django.utils import timezone

from veta.entorno.dominio.captura import TEMA_POR_CLASIFICAR
from veta.entorno.puertos.validacion import ValorPendiente

from .discurso import Afirmacion, AfirmacionActorMencionado, AfirmacionBlanco, Blanco, TemaDiscurso
from .recoleccion import ValorPropuesto


def _actor(clave: str) -> int | None:
    pk = (
        apps.get_model("plataforma", "Actor").objects.filter(clave=clave).values_list("pk", flat=True).first()
    )
    return None if pk is None else int(pk)


class RepositorioValidacionOrm:
    def valor(self, pk: int) -> ValorPendiente | None:
        v = ValorPropuesto.objects.select_related("afirmacion").filter(pk=pk).first()
        if v is None:
            return None
        return ValorPendiente(
            v.pk,
            v.campo,
            v.valor,
            str(v.estado_id),
            v.afirmacion.afirmacion_id,
            v.afirmacion.vigente,  # type: ignore[attr-defined]
        )

    def existe(self, campo: str, clave: str) -> bool:
        if not clave:
            return False
        if campo == "tema":
            return (
                TemaDiscurso.objects.filter(clave=clave, vigente=True)
                .exclude(clave=TEMA_POR_CLASIFICAR)
                .exists()
            )
        if campo == "blanco":
            return Blanco.objects.filter(clave=clave, vigente=True).exists()
        return _actor(clave) is not None

    def crear_tema(self, clave: str, descripcion: str, ambito: str | None) -> None:
        TemaDiscurso.objects.create(clave=clave, descripcion=descripcion, ambito=ambito)

    def crear_blanco(self, clave: str, tipo: str, descripcion: str) -> None:
        Blanco.objects.create(clave=clave, tipo_id=tipo, descripcion=descripcion)

    def asignar(self, afirmacion_id: str, campo: str, clave: str) -> None:
        a = Afirmacion.objects.get(afirmacion_id=afirmacion_id)
        if campo == "tema":
            a.tema = TemaDiscurso.objects.get(clave=clave)
            a.save(update_fields=["tema", "actualizado_en"])
        elif campo == "blanco":
            AfirmacionBlanco.objects.get_or_create(afirmacion=a, blanco=Blanco.objects.get(clave=clave))
        else:
            AfirmacionActorMencionado.objects.get_or_create(afirmacion=a, actor_id=_actor(clave))

    def resolver(self, pk: int, estado: str, usuario_id: int | None) -> None:
        ValorPropuesto.objects.filter(pk=pk).update(
            estado_id=estado,
            resuelto_por=usuario_id,
            resuelto_en=timezone.now(),
            actualizado_en=timezone.now(),
        )

    def de_veta(self, afirmacion_ids: Sequence[str]) -> list[str]:
        return list(
            Afirmacion.objects.filter(
                afirmacion_id__in=list(afirmacion_ids),
                vigente=True,
                lote_captura__isnull=False,
                origen_registro_id="persona",
            )
            .order_by("afirmacion_id")
            .values_list("afirmacion_id", flat=True)
        )

    def fijar_verificacion(self, afirmacion_ids: Sequence[str], estado: str, usuario_id: int | None) -> int:
        return Afirmacion.objects.filter(afirmacion_id__in=list(afirmacion_ids)).update(
            estado_verificacion_id=estado, revisado_por=usuario_id, actualizado_en=timezone.now()
        )
