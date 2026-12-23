"""Pasa por el detector de posibles encuestas los textos de plata que aún no se revisaron (E8, sesión 4).

Idempotente. Las notas que ya son de una encuesta registrada entran ligadas a ella («ya registrada»).
"""

from typing import Any

from django.core.management.base import BaseCommand

from veta.entorno.adaptadores.tareas.encuestas import detectar


class Command(BaseCommand):
    help = "Detecta notas que parecen difundir una encuesta y las manda a la bandeja (E8)"

    def handle(self, *args: Any, **opciones: Any) -> None:
        self.stdout.write(f"posibles encuestas nuevas: {detectar()}")
