"""Importa a una campaña los hallazgos del paquete de discurso, en borrador (RF-G-10, ADR-026).

Uso (dentro del contenedor web):
    docker compose exec web python manage.py importar_hallazgos --campana <id>
    docker compose exec web python manage.py importar_hallazgos --campana <id> --version-id <id>

Sin `--version-id` toma la versión procesada más reciente del paquete de discurso. Es seguro repetirlo: lo
que la campaña ya tiene no se toca ni se duplica. Los hechos que respaldan cada hallazgo (afirmaciones,
encuestas, eventos…) deben estar ya importados; si no, el comando lo dice y no hace nada.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import IntegrityError

from veta.hallazgos.adaptadores.tareas.importacion import importar, version_del_paquete
from veta.hallazgos.aplicacion.importar_hallazgos import DiscursoSinImportar


class Command(BaseCommand):
    help = "Importa a una campaña los hallazgos del paquete de discurso (siempre en borrador)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--campana", type=int, required=True, help="Id de la campaña que los recibe")
        parser.add_argument(
            "--version-id", type=int, help="Id de la versión del paquete (por defecto, la última)"
        )

    def handle(self, *args: Any, **opciones: Any) -> None:
        version = opciones["version_id"] or version_del_paquete()
        if version is None:
            raise CommandError("No hay ninguna versión procesada del paquete de discurso")
        try:
            r = importar(opciones["campana"], version)
        except DiscursoSinImportar as error:
            raise CommandError(str(error)) from error
        except IntegrityError as error:
            raise CommandError(
                f"No se pudo importar a la campaña {opciones['campana']} (¿existe?): {error}"
            ) from error

        for p in r.problemas:
            lugar = f"fila {p.fila}" if p.fila else "archivo"
            columna = f", {p.columna}" if p.columna else ""
            self.stdout.write(f"  [{p.accion}] {lugar}{columna}: {p.detalle}")
        resumen = (
            f"Versión {version}, campaña {opciones['campana']}: {r.estado}. "
            f"Leídos {r.filas_leidas}, creados {r.creados}, ya existentes {r.ya_existentes}, "
            f"detenidos {r.detenidos}."
        )
        if r.estado == "detenida":
            raise CommandError(resumen)
        self.stdout.write(resumen)
