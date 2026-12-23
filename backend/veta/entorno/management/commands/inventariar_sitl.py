"""Inventario del SITL a mano (IC-11, E10 sesión 5).

`python manage.py inventariar_sitl --registro lalo-lxii`   (clave = <actor>-<legislatura> de la semilla)
`python manage.py inventariar_sitl --gaceta t-lxii-ini-20130312-1`   (texto de la Gaceta de una pieza)
"""

import json
from argparse import ArgumentParser
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.tareas.registros import inventariar, traer_gaceta


class Command(BaseCommand):
    help = (
        "Lee el SITL de un registro legislativo de la semilla, o el texto de la Gaceta de una pieza. "
        "Sale a la red."
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        grupo = parser.add_mutually_exclusive_group(required=True)
        grupo.add_argument("--registro", help="Clave del registro (p. ej. lalo-lxii)")
        grupo.add_argument("--gaceta", help="registro_id de una iniciativa o punto de acuerdo")
        grupo.add_argument("--lista", action="store_true", help="Lista los registros de la semilla")

    def handle(self, *args: Any, **opciones: Any) -> None:
        if opciones["lista"]:
            for clave, r in semillas.registros_legislativos().items():
                self.stdout.write(f"{clave}: {r.base_url} dipt={r.dipt}")
            return
        if opciones["registro"]:
            resumen = inventariar(opciones["registro"])
        else:
            resumen = traer_gaceta(opciones["gaceta"])
        self.stdout.write(json.dumps(resumen, ensure_ascii=False, indent=1, default=str))
        if resumen.get("errores"):
            raise CommandError("La corrida tuvo errores (ver arriba)")
