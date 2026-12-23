"""Genera una tesela PMTiles de E7 con Tippecanoe (E7, Sesión 3, ADR-004, RT-16).

Se corre en el trabajador (tiene Tippecanoe y el volumen `tiles` con escritura), como el mapa base:

    docker compose -f compose.yaml -f compose.dev.yaml run --rm worker \
        python manage.py generar_teselas localidades <version_id>

La tesela queda en el volumen `tiles` con su huella en `manifiesto_capas.json`, y se sirve por
`/tiles/<archivo>` como el mapa base. La de localidades también la genera solo el suscriptor de
`plata.conjunto_validado` cuando se valida el ITER; la de cobertura móvil y la de red carretera
no tienen conjunto cargado todavía (P-20) y se generan con este comando cuando su fuente se cargue.
"""

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from veta.ingesta.aplicacion import linaje
from veta.territorial.adaptadores.mapa_base.herramientas import HerramientasSistema
from veta.territorial.adaptadores.orm.repositorio_cruces import RepositorioTeselasOrm
from veta.territorial.aplicacion.generar_teselas import TeselasImposibles, generar_teselas
from veta.territorial.dominio.teselas import CAPAS


class Command(BaseCommand):
    help = "Genera una tesela PMTiles de E7 (localidades, cobertura_movil o red_carretera)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("capa", help=f"Una de: {', '.join(CAPAS)}")
        parser.add_argument("version_id", type=int, help="Id de la versión de origen")

    def handle(self, *args: Any, **opciones: Any) -> None:
        try:
            generada = generar_teselas(
                str(opciones["capa"]),
                int(opciones["version_id"]),
                repo=RepositorioTeselasOrm(),
                herramientas=HerramientasSistema(),
                salida=Path(settings.VETA_TILES_DIR),
                trabajo=Path(settings.VETA_TILES_DIR) / ".trabajo",
                registrar_linaje=linaje.registrar_linaje,
            )
        except TeselasImposibles as error:
            raise CommandError(str(error)) from error
        self.stdout.write(
            self.style.SUCCESS(
                f"Tesela {generada.archivo}: {generada.tamano} bytes, sha256 {generada.sha256[:12]}…"
            )
        )
