"""Recalcula a mano segmentos, prioridad y escenarios de una campaña (E4), sin esperar un evento.

Útil para las campañas que no recibieron un paquete (el trabajador recalcula las de quien lo subió).
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from veta.plataforma.aplicacion import seguridad
from veta.territorial.adaptadores.orm.repositorio_recalculo import RepositorioRecalculoOrm
from veta.territorial.aplicacion.recalcular_campana import recalcular


class Command(BaseCommand):
    help = "Recalcula segmentos, prioridad y escenarios de una campaña"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("campana_id", type=int)

    def handle(self, *args: Any, **opciones: Any) -> None:
        campana_id = int(opciones["campana_id"])
        # En una transacción: el recálculo publica `territorial.prioridad_actualizada` en el outbox (E11).
        with seguridad.con_contexto(None, [campana_id]), transaction.atomic():
            r = recalcular(campana_id, repo=RepositorioRecalculoOrm(), forzar=True)
        if r is None:
            raise CommandError(f"No existe la campaña {campana_id}")
        self.stdout.write(
            f"Campaña {campana_id}, versión {r.parametros_id}: {r.segmentos} segmentos, "
            f"{r.prioridades} municipios con prioridad y {r.escenarios} escenarios."
        )
