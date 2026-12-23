"""Exporta lotes de captura para extraerlos por archivo (C-61, ADR-052): el ZIP de «Exportar lote».

Solo lee la base (deja bitácora). Por cada lote escribe `<lote_id>_extraccion.zip` en la carpeta de salida:
texto
numerado, instrucciones, referencias y la plantilla `paquete/` del contrato 1.4.

Ejemplo:
    python manage.py exportar_lote prensa-2026-0001 prensa-2026-0002 --salida /salida
"""

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.extraccion_lote import ExtraccionLoteOrm
from veta.entorno.aplicacion import extraccion_lote as casos


class Command(BaseCommand):
    help = "Exporta lotes de captura en el ZIP de extracción por archivo (texto, instrucciones y plantilla)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("lote_id", nargs="+")
        parser.add_argument("--salida", default=".", help="Carpeta donde se escriben los ZIP")

    def handle(self, *args: Any, **opciones: Any) -> None:
        salida = Path(opciones["salida"])
        salida.mkdir(parents=True, exist_ok=True)
        instrucciones = semillas.leer_texto(casos.INSTRUCCIONES)
        for lote_id in opciones["lote_id"]:
            try:
                with transaction.atomic():
                    nombre, contenido = casos.exportar_lote(
                        ExtraccionLoteOrm(),
                        lote_id,
                        instrucciones=instrucciones,
                        ahora=timezone.now(),
                        usuario_id=None,
                    )
            except casos.LoteInexistente as error:
                raise CommandError(str(error)) from error
            (salida / nombre).write_bytes(contenido)
            self.stdout.write(f"{nombre}: {len(contenido):,} bytes")
