"""Corrige la ficha de una versión de bronce (ADR-041), con motivo obligatorio y bitácora.

Ejemplo:
    python manage.py corregir_ficha 1 --fecha-obtencion 2026-10-31 --fecha-corte 2025-07-31 \\
        --motivo "Error de captura del año en la fecha de obtención"
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from veta.ingesta.adaptadores.orm.repositorio import RepositorioCorreccionOrm
from veta.ingesta.aplicacion.corregir_ficha import corregir_ficha_version
from veta.ingesta.dominio.ficha import CAMPOS_CORREGIBLES


class Command(BaseCommand):
    help = "Corrige versión, licencia, URL o fechas de la ficha de una versión de bronce (con motivo)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("version_id", type=int)
        for campo in CAMPOS_CORREGIBLES:
            # Django ya usa --version para su propia opción: el campo «version» va como --version-publicada.
            opcion = "--version-publicada" if campo == "version" else f"--{campo.replace('_', '-')}"
            parser.add_argument(opcion, dest=campo, help="Valor corregido ('' lo vacía)")
        parser.add_argument("--motivo", default="", help="Por qué se corrige (obligatorio)")
        parser.add_argument("--usuario", type=int, default=None, help="Id del usuario que corrige")

    def handle(self, *args: Any, **opciones: Any) -> None:
        if not str(opciones["motivo"]).strip():
            raise CommandError("Falta el motivo de la corrección (--motivo)")
        cambios = {c: opciones[c] for c in CAMPOS_CORREGIBLES if opciones.get(c) is not None}
        try:
            resultado = corregir_ficha_version(
                opciones["version_id"],
                cambios,
                motivo=opciones["motivo"],
                repo=RepositorioCorreccionOrm(),
                usuario_id=opciones["usuario"],
                transaccion=transaction.atomic,
            )
        except ValueError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(
            self.style.SUCCESS(
                f"Ficha de la versión {opciones['version_id']} corregida: "
                f"{resultado['antes']} → {resultado['despues']}"
            )
        )
