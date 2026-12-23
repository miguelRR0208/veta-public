"""Pide a cada módulo llenar hacia atrás el linaje de lo que calculó (E6; evento `ingesta.linaje_solicitado`).

El despachador de eventos lo entrega a territorial (datos citables) y hallazgos; las exportaciones guardan su
linaje desde E6 (las anteriores conservan su texto de fuentes)."""

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from veta.ingesta.aplicacion.linaje import solicitar_llenado


class Command(BaseCommand):
    help = "Publica ingesta.linaje_solicitado para llenar hacia atrás operacion.linaje."

    def handle(self, *args: Any, **opciones: Any) -> None:
        with transaction.atomic():
            publicado = solicitar_llenado(timezone.now())
        self.stdout.write("Solicitud publicada" if publicado else "Ya estaba publicada")
