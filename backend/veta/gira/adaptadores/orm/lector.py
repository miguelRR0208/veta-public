"""Lectura de eventos y visitas con el ORM (implementa `LectorGira`).

Las visitas de un municipio salen de `lectura.visita`, que ya une cada evento con su documento y su medio
(`gira` no importa las tablas de `entorno`). Un evento suelto se lee de `oro.evento`.
"""

from collections import Counter
from collections.abc import Collection
from datetime import date
from typing import Any

from django.db import connection

from veta.gira.puertos.lectura import (
    ActorEvento,
    ActorVisitas,
    EventoLeido,
    Ubicacion,
    VisitaLeida,
    VisitasActor,
    VisitasMunicipio,
)

from .eventos import Evento, EventoActor


class LectorGiraOrm:
    def ubicar(self, ids: Collection[str]) -> list[Ubicacion]:
        filas = Evento.objects.filter(vigente=True, evento_id__in=list(ids)).values_list("pk", "evento_id")
        return [Ubicacion("evento", pk, clave) for pk, clave in filas]

    def evento(self, evento_id: str) -> EventoLeido | None:
        e = Evento.objects.select_related("actor").filter(evento_id=evento_id).first()
        if e is None:
            return None
        con = EventoActor.objects.filter(evento=e).select_related("actor").order_by("actor__nombre")
        return EventoLeido(
            evento_id=e.evento_id,
            actor=ActorEvento(e.actor.clave, e.actor.nombre, e.actor.tipo_id),
            fecha=e.fecha,
            fecha_es_publicacion=e.fecha_es_publicacion,
            tipo=e.tipo_id,
            cvegeo=e.cvegeo,
            localidad=e.localidad,
            con_quien=tuple(x.actor.nombre for x in con),
            doc_id=e.doc_id,
            vigente=e.vigente,
            notas=e.notas,
        )

    def visitas_municipio(self, cvegeo: str) -> VisitasMunicipio:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT evento_id, actor_clave, actor_nombre, actor_tipo, fecha, fecha_es_publicacion, tipo,
                       localidad, con_quien, doc_id, documento_titulo, documento_url, medio, medio_propio
                FROM lectura.visita WHERE cvegeo = %s ORDER BY fecha DESC, evento_id
                """,
                [cvegeo],
            )
            filas: list[tuple[Any, ...]] = cursor.fetchall()

        visitas = tuple(
            VisitaLeida(
                evento_id=f[0],
                actor=ActorEvento(f[1], f[2], f[3]),
                fecha=f[4],
                fecha_es_publicacion=f[5],
                tipo=f[6],
                localidad=f[7],
                con_quien=tuple(f[8] or ()),
                doc_id=f[9],
                documento_titulo=f[10],
                documento_url=f[11],
                medio=f[12],
                medio_propio=f[13],
            )
            for f in filas
        )
        por_actor = Counter((v.actor.clave, v.actor.nombre, v.actor.tipo) for v in visitas)
        return VisitasMunicipio(
            cvegeo=cvegeo,
            total=len(visitas),
            con_fecha_del_evento=sum(1 for v in visitas if not v.fecha_es_publicacion),
            con_fecha_de_publicacion=sum(1 for v in visitas if v.fecha_es_publicacion),
            primera_fecha=min((v.fecha for v in visitas), default=None),
            ultima_fecha=max((v.fecha for v in visitas), default=None),
            por_actor=tuple(
                ActorVisitas(ActorEvento(*clave), total)
                for clave, total in sorted(por_actor.items(), key=lambda x: (-x[1], x[0][0]))
            ),
            visitas=visitas,
        )

    def visitas_actor(self, actor: str, desde: date | None, hasta: date | None) -> VisitasActor:
        """Eventos del actor o en los que acompaña (decisión del 5 nov), con municipio y vigentes."""
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT v.evento_id, v.actor_clave, v.actor_nombre, v.actor_tipo, v.fecha,
                       v.fecha_es_publicacion, v.tipo, v.localidad, v.con_quien, v.doc_id, v.documento_titulo,
                       v.documento_url, v.medio, v.medio_propio, v.cvegeo, v.actor_clave <> %s AS acompana
                FROM lectura.visita v
                WHERE (v.actor_clave = %s OR EXISTS (
                        SELECT 1 FROM oro.evento_actor ea JOIN oro.actor c ON c.id = ea.actor_id
                        WHERE ea.evento_id = v.evento_pk AND c.clave = %s))
                  AND (%s::date IS NULL OR v.fecha >= %s::date)
                  AND (%s::date IS NULL OR v.fecha <= %s::date)
                ORDER BY v.fecha DESC, v.evento_id
                """,
                [actor, actor, actor, desde, desde, hasta, hasta],
            )
            filas: list[tuple[Any, ...]] = cursor.fetchall()
        visitas = tuple(
            VisitaLeida(
                evento_id=f[0],
                actor=ActorEvento(f[1], f[2], f[3]),
                fecha=f[4],
                fecha_es_publicacion=f[5],
                tipo=f[6],
                localidad=f[7],
                con_quien=tuple(f[8] or ()),
                doc_id=f[9],
                documento_titulo=f[10],
                documento_url=f[11],
                medio=f[12],
                medio_propio=f[13],
                cvegeo=f[14],
                acompana=f[15],
            )
            for f in filas
        )
        municipios = Counter(v.cvegeo for v in visitas if v.cvegeo)
        return VisitasActor(
            actor=actor,
            total=len(visitas),
            municipios=tuple(sorted(municipios.items(), key=lambda x: (-x[1], x[0]))),
            con_fecha_de_publicacion=sum(1 for v in visitas if v.fecha_es_publicacion),
            primera_fecha=min((v.fecha for v in visitas), default=None),
            ultima_fecha=max((v.fecha for v in visitas), default=None),
            visitas=visitas,
        )
