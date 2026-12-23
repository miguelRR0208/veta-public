"""Conexiones entre módulos que el contrato de capas declara independientes (`veta.gira | veta.entorno`).

Ninguno importa al otro: aquí, fuera de los dos, se le pasa a cada uno la función de la capa de aplicación
del otro que necesita (decisión del 11 nov, E9). Hoy: las visitas de un actor (gira) para la ficha de rival y
la actividad (entorno).
"""

from datetime import date

from django.apps import AppConfig

from veta.entorno.puertos.conversacion import VisitaDeActor, VisitasDeActor
from veta.gira.aplicacion import lectura


def _visitas_del_actor(actor: str, desde: date | None, hasta: date | None) -> VisitasDeActor:
    v = lectura.visitas_del_actor(actor, desde, hasta)
    return VisitasDeActor(
        total=v.total,
        municipios=v.municipios,
        con_fecha_de_publicacion=v.con_fecha_de_publicacion,
        primera=v.primera_fecha,
        ultima=v.ultima_fecha,
        visitas=tuple(
            VisitaDeActor(
                evento_id=x.evento_id,
                fecha=x.fecha,
                fecha_es_publicacion=x.fecha_es_publicacion,
                tipo=x.tipo,
                cvegeo=x.cvegeo,
                localidad=x.localidad,
                acompana=x.acompana,
                doc_id=x.doc_id,
                titulo=x.documento_titulo,
                url=x.documento_url,
                medio=x.medio,
                medio_propio=x.medio_propio,
            )
            for x in v.visitas
        ),
    )


class ConexionesConfig(AppConfig):
    name = "config"
    label = "conexiones"
    verbose_name = "Conexiones entre módulos"

    def ready(self) -> None:
        from veta.entorno.aplicacion import conversacion

        conversacion.configurar_visitas(_visitas_del_actor)
