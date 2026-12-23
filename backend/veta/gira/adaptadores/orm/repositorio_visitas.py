"""Visitas registradas en VETA con el ORM (implementa `RepositorioVisitas`; E11).

El documento se lee de `oro.documento` por SQL de solo lectura (gira no importa las tablas de `entorno`,
ADR-035); el catálogo de actores, de `plataforma`.
"""

from datetime import date

from django.apps import apps
from django.db import connection, transaction

from veta.gira.dominio.visitas import ORIGEN_VETA, VisitaNueva
from veta.plataforma.aplicacion import catalogo_actores

from .eventos import Evento, EventoActor


class RepositorioVisitasOrm:
    def fecha_documento(self, doc_id: str) -> date | None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT fecha FROM oro.documento WHERE doc_id = %s AND vigente", [doc_id])
            fila = cursor.fetchone()
        return None if fila is None else fila[0]

    def municipios(self, entidades: list[str]) -> list[tuple[str, str]]:
        """(cvegeo, nombre) de los municipios de las entidades del nodo, para el formulario."""
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT cvegeo, nombre FROM oro.territorio WHERE nivel = 'municipio' "
                "AND left(cvegeo, 2) = ANY(%s) ORDER BY nombre, cvegeo",
                [entidades],
            )
            return [(c, n) for c, n in cursor.fetchall()]

    def actores_vigentes(self) -> set[int]:
        return {a.id for a in catalogo_actores.catalogo().values() if a.activo}

    def tipos_evento(self) -> set[str]:
        modelo = apps.get_model("plataforma", "DomTipoEvento")
        return set(modelo.objects.filter(activo=True).values_list("clave", flat=True))

    def ids(self) -> set[str]:
        return set(Evento.objects.values_list("evento_id", flat=True))

    def crear(self, evento_id: str, v: VisitaNueva, version_id: int, usuario_id: int | None) -> int:
        with transaction.atomic():
            evento = Evento.objects.create(
                evento_id=evento_id,
                actor_id=v.actor_id,
                fecha=v.fecha,
                fecha_es_publicacion=v.fecha_es_publicacion,
                cvegeo=v.cvegeo,
                localidad=v.localidad.strip() or None,
                tipo_id=v.tipo,
                doc_id=v.doc_id,
                version_id=version_id,
                primera_version_id=version_id,
                vigente=True,
                origen_registro_id=ORIGEN_VETA,
                capturado_por=usuario_id,
                creado_por=usuario_id,
            )
            EventoActor.objects.bulk_create(
                EventoActor(evento=evento, actor_id=a, creado_por=usuario_id) for a in v.acompanantes
            )
        return int(evento.pk)

    def retirar(self, evento_id: str) -> int | None:
        evento = (
            Evento.objects.filter(evento_id=evento_id, origen_registro_id=ORIGEN_VETA, vigente=True)
            .only("pk")
            .first()
        )
        if evento is None:
            return None
        Evento.objects.filter(pk=evento.pk).update(vigente=False)
        return int(evento.pk)
