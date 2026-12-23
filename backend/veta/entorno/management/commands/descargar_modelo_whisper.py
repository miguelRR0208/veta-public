"""Baja el modelo de faster-whisper al volumen del transcriptor (una sola vez; salida deliberada a la red)."""

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.transcripcion import descargar_modelo
from veta.plataforma.aplicacion import operacion


class Command(BaseCommand):
    help = (
        "Descarga el modelo de Whisper (por omisión, el de la semilla de parámetros) al volumen de modelos."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--modelo", default="", help="base, small o medium (los permitidos en la semilla)"
        )

    def handle(self, *args: Any, **opciones: Any) -> None:
        p = semillas.parametros()
        modelo = opciones["modelo"] or p.modelo_whisper
        if modelo not in p.modelos_whisper:
            raise CommandError(f"Modelo no permitido: {modelo} ({', '.join(p.modelos_whisper)})")
        ruta = descargar_modelo(modelo, Path(settings.VETA_TRANSCRIPCION_MODELOS))
        operacion.registrar_en_bitacora(
            "alta",
            objeto_tipo="modelo_whisper",
            objeto_id=None,
            usuario_id=None,
            detalle={"paso": "modelo_descargado", "modelo": modelo},
        )
        self.stdout.write(f"Modelo {modelo} en {ruta}")
