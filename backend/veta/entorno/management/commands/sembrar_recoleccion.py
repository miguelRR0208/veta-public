"""Siembra los catálogos de la recolección del discurso (E10) desde `catalogos/discurso/`.

Idempotente: correrlo dos veces no cambia nada. Solo crea lo que falta (actores, medios, temas y búsquedas,
entre ellas las de demanda por municipio y tema de E11, que rotan por semana) y
completa los patrones de los actores que no tienen ninguno; lo editado en el panel no se toca.
"""

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.repositorio_recoleccion import RepositorioSemillasOrm
from veta.entorno.aplicacion.sembrar_recoleccion import ServiciosActores, sembrar
from veta.plataforma.aplicacion import catalogo_actores, operacion


def _municipios() -> dict[str, str]:
    """Municipios de las entidades del nodo, para las búsquedas de demanda (E11)."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT cvegeo, nombre FROM oro.territorio "
            "WHERE nivel = 'municipio' AND left(cvegeo, 2) = ANY(%s)",
            [list(settings.VETA_ENTIDADES)],
        )
        return dict(cursor.fetchall())


class Command(BaseCommand):
    help = "Siembra actores, medios, temas y búsquedas de la recolección del discurso (E10)"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--carpeta", help="Otra carpeta de semillas (por omisión, catalogos/discurso)")

    def handle(self, *args: Any, **opciones: Any) -> None:
        base = Path(opciones["carpeta"]) if opciones.get("carpeta") else None
        resultado = sembrar(
            semillas.semillas(base, municipios=_municipios()),
            repo=RepositorioSemillasOrm(),
            actores=ServiciosActores(
                sembrar=catalogo_actores.sembrar,
                completar_patrones=catalogo_actores.completar_patrones,
                catalogo=catalogo_actores.catalogo,
            ),
        )
        detalle = {
            "actores_creados": resultado.actores_creados,
            "patrones_completados": resultado.patrones_completados,
            "medios_creados": resultado.medios_creados,
            "temas_creados": resultado.temas_creados,
            "sectores_creados": resultado.sectores_creados,
            "busquedas_creadas": resultado.busquedas_creadas,
            "busquedas_sin_actor": resultado.busquedas_sin_actor,
        }
        operacion.registrar_en_bitacora("alta", objeto_tipo="semilla_recoleccion", detalle=detalle)
        for clave, valor in detalle.items():
            self.stdout.write(f"{clave}: {valor}")
