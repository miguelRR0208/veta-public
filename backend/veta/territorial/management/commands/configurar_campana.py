"""Aplica la configuración electoral por omisión a una campaña (decisiones A y K de E4, 4 nov).

    python manage.py configurar_campana <campana_id> [--archivo catalogos/configuracion_por_omision.csv]

Solo llena lo que la campaña no tenga (elecciones de referencia, indicadores de necesidad). Si una elección
o un indicador de la lista no está cargado, lo avisa y no inventa pesos. Corre en el contexto de seguridad de
esa campaña y deja una versión nueva de la configuración (bitácora y evento) si cambió algo.
"""

import csv
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from veta.plataforma.aplicacion import configuracion, seguridad
from veta.territorial.adaptadores.orm.repositorio_configuracion import RepositorioConfiguracionOrm
from veta.territorial.aplicacion.configuracion_electoral import ConfiguracionInvalida, aplicar_por_omision
from veta.territorial.dominio.configuracion_electoral import leer_omision

ARCHIVO = Path(settings.BASE_DIR) / "catalogos" / "configuracion_por_omision.csv"


class Command(BaseCommand):
    help = "Llena la configuración electoral por omisión de una campaña (referencias y necesidad)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("campana_id", type=int)
        parser.add_argument("--archivo", type=Path, default=ARCHIVO)

    def handle(self, *args: Any, **opciones: Any) -> None:
        campana_id: int = opciones["campana_id"]
        archivo: Path = opciones["archivo"]
        try:
            with archivo.open(encoding="utf-8-sig", newline="") as f:
                filas = leer_omision(csv.DictReader(f))
        except (OSError, ConfiguracionInvalida) as error:
            raise CommandError(str(error)) from error
        with seguridad.con_contexto(None, [campana_id]):
            datos = configuracion.campana(campana_id)
            if datos is None:
                raise CommandError(f"La campaña {campana_id} no existe")
            r = aplicar_por_omision(
                campana_id, datos.cve_ent, filas, usuario_id=None, repo=RepositorioConfiguracionOrm()
            )
        for aviso in r.avisos:
            self.stdout.write(self.style.WARNING(aviso))
        self.stdout.write(
            f"Campaña {campana_id}: {len(r.referencias)} elecciones de referencia, "
            f"{len(r.indicadores)} indicadores de necesidad, versión {r.version or 'sin cambios'}"
        )
