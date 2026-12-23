"""Propuestas consolidadas en VETA con el ORM (implementa `RepositorioConsolidar`; E9, sesión 2)."""

from collections import defaultdict

from django.apps import apps
from django.db import transaction

from veta.entorno.aplicacion.consolidar_propuestas import CONJUNTO
from veta.entorno.dominio.consolidar import AfirmacionPorConsolidar, PropuestaNueva
from veta.entorno.dominio.conversacion import TIPOS_PROPUESTA

from .discurso import (
    Afirmacion,
    AfirmacionMunicipio,
    Propuesta,
    PropuestaAfirmacion,
    PropuestaMunicipio,
    TemaDiscurso,
)


def _municipios(ids: list[int]) -> dict[int, list[str]]:
    salida: dict[int, list[str]] = defaultdict(list)
    for a, cvegeo in AfirmacionMunicipio.objects.filter(afirmacion_id__in=ids).values_list(
        "afirmacion_id", "cvegeo"
    ):
        salida[a].append(cvegeo)
    return salida


class RepositorioConsolidarOrm:
    def afirmaciones(self, claves: tuple[str, ...]) -> list[AfirmacionPorConsolidar]:
        filas = list(
            Afirmacion.objects.filter(afirmacion_id__in=claves, vigente=True).values_list(
                "pk", "afirmacion_id", "actor__clave", "tipo_id", "tema__clave", "concrecion_id"
            )
        )
        ids = [f[0] for f in filas]
        ligadas = set(
            PropuestaAfirmacion.objects.filter(afirmacion_id__in=ids, propuesta__vigente=True).values_list(
                "afirmacion_id", flat=True
            )
        )
        municipios = _municipios(ids)
        return [
            AfirmacionPorConsolidar(
                clave, actor, tipo, tema, concrecion, tuple(municipios[pk]), pk in ligadas
            )
            for pk, clave, actor, tipo, tema, concrecion in filas
        ]

    def temas(self) -> dict[str, str | None]:
        return dict(TemaDiscurso.objects.filter(vigente=True).values_list("clave", "ambito"))

    def concreciones(self) -> set[str]:
        modelo = apps.get_model("plataforma", "DomConcrecion")
        return set(modelo.objects.filter(activo=True).values_list("clave", flat=True))

    def ids(self) -> set[str]:
        return set(Propuesta.objects.values_list("propuesta_id", flat=True))

    def crear(self, propuesta_id: str, p: PropuestaNueva, version_id: int, usuario_id: int | None) -> int:
        actor = apps.get_model("plataforma", "Actor").objects.get(clave=p.actor)
        with transaction.atomic():
            propuesta = Propuesta.objects.create(
                propuesta_id=propuesta_id,
                actor=actor,
                tema=TemaDiscurso.objects.get(clave=p.tema),
                descripcion_corta=p.descripcion,
                concrecion_id=p.concrecion,
                notas=p.notas,
                version_id=version_id,
                primera_version_id=version_id,
                vigente=True,
                creado_por=usuario_id,
            )
            PropuestaAfirmacion.objects.bulk_create(
                PropuestaAfirmacion(propuesta=propuesta, afirmacion=a, creado_por=usuario_id)
                for a in Afirmacion.objects.filter(afirmacion_id__in=p.afirmaciones)
            )
            PropuestaMunicipio.objects.bulk_create(
                PropuestaMunicipio(propuesta=propuesta, cvegeo=c, creado_por=usuario_id) for c in p.municipios
            )
        return int(propuesta.pk)

    def retirar(self, propuesta_id: str) -> int | None:
        propuesta = (
            Propuesta.objects.filter(propuesta_id=propuesta_id, primera_version__conjunto__nombre=CONJUNTO)
            .only("pk")
            .first()
        )
        if propuesta is None:
            return None
        Propuesta.objects.filter(pk=propuesta.pk).update(vigente=False)
        return int(propuesta.pk)

    def por_consolidar(self, actor: str | None = None) -> list[tuple[str, str, str, str, str, str]]:
        """(afirmacion_id, actor, tipo, tema, concreción, texto) de las propuestas o compromisos vigentes
        que aún no están en una propuesta."""
        ligadas = PropuestaAfirmacion.objects.filter(propuesta__vigente=True).values("afirmacion_id")
        q = Afirmacion.objects.filter(vigente=True, tipo_id__in=TIPOS_PROPUESTA).exclude(pk__in=ligadas)
        if actor:
            q = q.filter(actor__clave=actor)
        return list(
            q.order_by("actor__clave", "tema__clave", "afirmacion_id").values_list(
                "afirmacion_id", "actor__clave", "tipo_id", "tema__clave", "concrecion_id", "texto"
            )
        )
