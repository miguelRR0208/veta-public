"""Siembra ámbitos, temas, indicadores y metodologías (idempotente).

Lo corre `migrar`, después de las fuentes: cada indicador apunta a su conjunto.
"""

from typing import Any

from django.core.management.base import BaseCommand

from veta.territorial.adaptadores.orm.semillas_indicadores import cargar_indicadores


class Command(BaseCommand):
    help = "Carga o actualiza ámbitos, temas, indicadores y metodologías desde backend/catalogos."

    def handle(self, *args: Any, **opciones: Any) -> None:
        r = cargar_indicadores()
        self.stdout.write(
            self.style.SUCCESS(
                f"Ámbitos, temas e indicadores: {r.creados} creados, {r.actualizados} actualizados"
            )
        )
