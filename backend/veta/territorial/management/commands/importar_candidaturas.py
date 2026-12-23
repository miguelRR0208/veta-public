"""Importa candidaturas desde un CSV (solo quien encabeza, R4). Todo o nada: con un error no se importa nada.

Ejemplo: `python manage.py importar_candidaturas /datos/candidaturas_2024.csv`. El formato está en
`veta.territorial.aplicacion.importar_candidaturas`. El CSV vive fuera del repositorio (R9).
"""

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from veta.plataforma.aplicacion.operacion import registrar_en_bitacora
from veta.territorial.adaptadores.orm.repositorio_electoral import RepositorioElectoralOrm
from veta.territorial.aplicacion.importar_candidaturas import importar_candidaturas, leer_csv, lineas_de_error


class Command(BaseCommand):
    help = "Importa candidaturas (quien encabeza) desde un CSV; todo o nada."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("ruta", type=Path)

    def handle(self, *args: Any, **opciones: Any) -> None:
        ruta: Path = opciones["ruta"]
        with ruta.open(encoding="utf-8-sig", newline="") as archivo:
            leido = leer_csv(archivo)
        with transaction.atomic():
            resultado = importar_candidaturas(leido, fuente=ruta.name, repo=RepositorioElectoralOrm())
            if resultado.errores:
                raise CommandError("No se importó nada:\n" + "\n".join(lineas_de_error(resultado.errores)))
            registrar_en_bitacora(
                "alta",
                objeto_tipo="oro.candidatura",
                detalle={"archivo": ruta.name, "filas": resultado.guardadas},
            )
        self.stdout.write(self.style.SUCCESS(f"Candidaturas importadas: {resultado.guardadas}"))
