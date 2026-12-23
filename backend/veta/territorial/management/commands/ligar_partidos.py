"""Liga cada partido de los cómputos con el actor partido de la misma clave (guía 01, paso 16).

El recálculo de cada campaña ya lo hace antes de calcular; este comando sirve para hacerlo de inmediato y ver
qué partidos quedaron sin actor (esos se ligan a mano en el panel → Partidos, si corresponde).
"""

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from veta.territorial.adaptadores.orm.repositorio_recalculo import RepositorioRecalculoOrm
from veta.territorial.aplicacion.ligar_partidos import ligar_partidos


class Command(BaseCommand):
    help = "Liga los partidos de los cómputos con el actor partido de la misma clave"

    def handle(self, *args: Any, **opciones: Any) -> None:
        repo = RepositorioRecalculoOrm()
        with transaction.atomic():
            ligas = ligar_partidos(repo)
        self.stdout.write(f"Ligados: {', '.join(sorted(ligas)) or 'ninguno'}.")
        sin_liga = sorted(repo.partidos_sin_liga())
        if sin_liga:
            self.stdout.write(
                "Sin actor con la misma clave (lígalos en el panel → Partidos si corresponde): "
                f"{', '.join(sin_liga)}."
            )
