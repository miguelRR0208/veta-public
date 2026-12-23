"""Procesa a plata las versiones de bronce que siguen en `recibida` (idempotente)."""

from typing import Any

from django.core.management.base import BaseCommand

from veta.ingesta.adaptadores.tareas.procesamiento import procesar_pendientes, reprocesar_desactualizadas

ETIQUETAS = {
    "completa": "completas",
    "parcial": "parciales",
    "detenida": "detenidas",
    "existente": "ya procesadas",
    "sin_procesador": "sin procesador",
}


class Command(BaseCommand):
    help = "Procesa a plata las versiones de bronce en estado recibida (las que esperaban su procesador)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--reprocesar",
            action="store_true",
            help="También reprocesa desde bronce las versiones con reglas o procesador anteriores (E6). "
            "Puede tardar: el Marco Geoestadístico completo toma alrededor de un minuto.",
        )

    def handle(self, *args: Any, **opciones: Any) -> None:
        resumen = reprocesar_desactualizadas() if opciones["reprocesar"] else procesar_pendientes()
        partes = [f"{ETIQUETAS.get(e, e)}: {n}" for e, n in sorted(resumen.por_estado.items())]
        self.stdout.write(
            self.style.SUCCESS("Versiones procesadas. " + (", ".join(partes) or "ninguna pendiente"))
        )
