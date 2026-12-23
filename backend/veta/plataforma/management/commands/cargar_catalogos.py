"""Siembra los catálogos cerrados de forma idempotente (no con migraciones; Plan, convenciones)."""

from typing import Any

from django.core.management.base import BaseCommand

from veta.plataforma.adaptadores.orm.semillas import cargar_dominios


class Command(BaseCommand):
    help = "Carga o actualiza los catálogos cerrados desde backend/catalogos/dominios.csv (idempotente)."

    def handle(self, *args: Any, **opciones: Any) -> None:
        r = cargar_dominios()
        self.stdout.write(
            self.style.SUCCESS(
                f"Catálogos: {r.creados} creados, {r.actualizados} actualizados, "
                f"{r.desactivados} desactivados"
            )
        )
