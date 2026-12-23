"""Siembra las fuentes y los conjuntos de forma idempotente (no con migraciones; Plan, convenciones)."""

from typing import Any

from django.core.management.base import BaseCommand

from veta.ingesta.adaptadores.orm.semillas import cargar_dominios_bloqueados, cargar_fuentes_y_conjuntos


class Command(BaseCommand):
    help = "Carga o actualiza fuentes y conjuntos, y crea los dominios bloqueados que falten (idempotente)."

    def handle(self, *args: Any, **opciones: Any) -> None:
        r = cargar_fuentes_y_conjuntos()
        bloqueados = cargar_dominios_bloqueados()
        self.stdout.write(
            self.style.SUCCESS(
                f"Fuentes y conjuntos: {r.creados} creados, {r.actualizados} actualizados; "
                f"dominios bloqueados nuevos: {bloqueados}"
            )
        )
