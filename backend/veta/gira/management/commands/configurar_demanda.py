"""Siembra los indicadores de la demanda de una campaña (E11) si aún no tiene ninguno.

Lee `catalogos/indicador_demanda_por_omision.csv` (tema, indicador). Lo que no existe en esta base se omite
con su aviso; después se edita en el panel («Indicadores de la demanda»).
"""

import csv
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from veta.gira.adaptadores.orm.repositorio_demanda import RepositorioIndicadoresDemandaOrm
from veta.gira.aplicacion.indicadores_demanda import DemandaInvalida, sembrar
from veta.gira.dominio.demanda import leer_por_omision
from veta.plataforma.aplicacion import configuracion, seguridad

SEMILLA = Path(settings.BASE_DIR) / "catalogos" / "indicador_demanda_por_omision.csv"


class Command(BaseCommand):
    help = "Siembra los indicadores de la demanda de una campaña (solo si no tiene ninguno)"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("campana_id", type=int)

    def handle(self, *args: Any, **opciones: Any) -> None:
        campana_id = int(opciones["campana_id"])
        try:
            with SEMILLA.open(encoding="utf-8-sig", newline="") as f:
                pares = leer_por_omision(csv.DictReader(f))
        except DemandaInvalida as e:
            raise CommandError(f"Semilla inválida: {e}") from e
        with seguridad.con_contexto(None, [campana_id]):
            if configuracion.campana(campana_id) is None:
                raise CommandError(f"No existe la campaña {campana_id}")
            creados, avisos = sembrar(campana_id, pares, RepositorioIndicadoresDemandaOrm())
        for aviso in avisos:
            self.stdout.write(f"  {aviso}")
        self.stdout.write(f"Campaña {campana_id}: {creados} indicadores de la demanda sembrados.")
