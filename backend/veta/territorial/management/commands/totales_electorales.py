"""Imprime en CSV los totales de una elección por municipio, distrito local o estado, desde las casillas de
oro y con el reparto de las combinaciones (ADR-017), para compararlos con los cómputos oficiales del IEEZ.

Ejemplo: `python manage.py totales_electorales --cargo ayuntamiento --anio 2021 --nivel municipio`.
"""

import csv
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from veta.territorial.adaptadores.orm.repositorio_electoral import RepositorioElectoralOrm
from veta.territorial.aplicacion.totales_electorales import NIVELES, totales
from veta.territorial.dominio.reparto import REGLAS


class Command(BaseCommand):
    help = "Totales de una elección por municipio, distrito o estado, con el reparto de ADR-017 (CSV)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--cargo", required=True, help="gubernatura, diputacion_local o ayuntamiento")
        parser.add_argument("--anio", type=int, required=True)
        parser.add_argument("--nivel", choices=NIVELES, default="municipio")
        parser.add_argument(
            "--regla", choices=sorted(REGLAS), default="iguales", help="iguales, como el cómputo oficial"
        )

    def handle(self, *args: Any, **opciones: Any) -> None:
        grupos = totales(
            opciones["cargo"],
            opciones["anio"],
            opciones["nivel"],
            opciones["regla"],
            RepositorioElectoralOrm(),
        )
        escritor = csv.writer(self.stdout, lineterminator="\n")
        escritor.writerow(["demarcacion", "columna", "votos"])
        for demarcacion in sorted(grupos, key=lambda d: (len(d), d)):
            reparto = grupos[demarcacion]
            for clave, votos in sorted(reparto.por_partido.items()):
                escritor.writerow([demarcacion, clave, f"{float(votos):.2f}"])
            for clave, cantidad in sorted(reparto.otros.items()):
                escritor.writerow([demarcacion, clave, cantidad])
            escritor.writerow([demarcacion, "TOTAL", f"{float(reparto.total()):.2f}"])
