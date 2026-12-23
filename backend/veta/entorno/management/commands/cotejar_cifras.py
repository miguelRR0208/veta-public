"""Coteja las cifras citadas contra su valor oficial comparable (RF-M3-14, E8).

Idempotente. No toca las cifras que fijó una persona ni las de encuestas; conserva el juicio del paquete
cuando VETA no concluye. El resumen dice cuántas cambiaron y en qué estado quedaron.
"""

from typing import Any

from django.core.management.base import BaseCommand

from veta.entorno.adaptadores.tareas.verificacion import cotejar


class Command(BaseCommand):
    help = "Coteja las cifras citadas contra su valor oficial (E8)"

    def handle(self, *args: Any, **opciones: Any) -> None:
        r = cotejar()
        self.stdout.write(
            f"revisadas: {r.revisadas}; cambiadas: {r.cambiadas}; juicio del paquete conservado: "
            f"{r.conservadas_del_paquete}; omitidas (persona): {r.omitidas_persona}; "
            f"omitidas (encuesta): {r.omitidas_encuesta}"
        )
        for estado, n in sorted(r.por_estado.items()):
            self.stdout.write(f"  {estado}: {n}")
