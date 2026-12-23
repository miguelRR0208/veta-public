"""Recalcula los cruces espaciales de todas las unidades con una versión del Marco (E7, Sesión 3,
RT-14, IC-15, ADR-015).

Se corre en el trabajador (PostGIS y el volumen `tiles` no hacen falta aquí, pero los cruces son
trabajo pesado y no del panel):

    docker compose -f compose.yaml -f compose.dev.yaml run --rm worker \
        python manage.py calcular_cruces <version_marco_id>

También lo hace solo el suscriptor de `plata.conjunto_validado` cuando se valida el Marco; el
comando es para repetirlo a mano (por ejemplo, después de cargar unidades nuevas).
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from veta.territorial.adaptadores.tareas.cruces_y_teselas import recalcular_cruces


class Command(BaseCommand):
    help = "Recalcula los cruces espaciales de todas las unidades con una versión del Marco."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("version_marco_id", type=int, help="Id de la versión del Marco Geoestadístico")

    def handle(self, *args: Any, **opciones: Any) -> None:
        resultado = recalcular_cruces(int(opciones["version_marco_id"]))
        if resultado is None:
            raise CommandError(
                f"La versión {opciones['version_marco_id']} no es del Marco"
                " o no hay unidades: nada que calcular"
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Cruces: {resultado.cruces} en {resultado.unidades} unidades"
                + (
                    f" ({len(resultado.parciales)} parciales: {', '.join(resultado.parciales)})"
                    if resultado.parciales
                    else ""
                )
            )
        )
