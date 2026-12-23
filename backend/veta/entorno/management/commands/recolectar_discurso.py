"""Corrida de prensa a mano (E10, sesión 3).

`python manage.py recolectar_discurso --desde AAAA-MM-DD --hasta AAAA-MM-DD`
"""

import json
from argparse import ArgumentParser
from datetime import date
from typing import Any

from django.core.management.base import BaseCommand

from veta.entorno.adaptadores.tareas.recoleccion import correr_recoleccion


class Command(BaseCommand):
    help = "Busca, lee, depura y arma lotes de prensa en un rango [desde, hasta). Sale a la red."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--desde", required=True, type=date.fromisoformat, help="AAAA-MM-DD (incluido)")
        parser.add_argument("--hasta", required=True, type=date.fromisoformat, help="AAAA-MM-DD (excluido)")

    def handle(self, *args: Any, **opciones: Any) -> None:
        resumen = correr_recoleccion(opciones["desde"], opciones["hasta"])
        self.stdout.write(json.dumps(resumen, ensure_ascii=False, indent=1))
