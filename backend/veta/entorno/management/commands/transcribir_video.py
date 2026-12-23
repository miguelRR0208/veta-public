"""Transcribe a mano: un video de la bandeja (por su id de YouTube) o el siguiente de la cola, sin esperar la
ventana. Corre en el proceso del comando: úsalo dentro del servicio `transcriptor`."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from veta.entorno.adaptadores.orm.recoleccion import VideoCola
from veta.entorno.adaptadores.tareas import transcripcion
from veta.entorno.puertos.transcripcion import VIDEO


class Command(BaseCommand):
    help = "Transcribe un video de la bandeja (--video yt-<id>) o el siguiente de la cola."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--video", default="", help="id del video (yt-...)")

    def handle(self, *args: Any, **opciones: Any) -> None:
        if opciones["video"]:
            pk = VideoCola.objects.filter(video_id=opciones["video"]).values_list("pk", flat=True).first()
            if pk is None:
                raise CommandError("Ese video no está en la bandeja")
            resultado = transcripcion.transcribir_uno(VIDEO, int(pk))
        else:
            resultado = transcripcion.transcribir_cola()
        self.stdout.write(str(resultado or "Nada que transcribir (fuera de la ventana o cola vacía)"))
