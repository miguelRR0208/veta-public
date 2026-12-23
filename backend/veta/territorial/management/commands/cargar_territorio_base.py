"""Siembra las 32 entidades y valida la llave de campaña hacia la entidad (idempotente; lo corre `migrar`)."""

from typing import Any

from django.core.management.base import BaseCommand

from veta.territorial.adaptadores.orm.semillas import sembrar_entidades


class Command(BaseCommand):
    help = "Siembra las 32 entidades del INEGI en oro y valida la llave de campana.cve_ent (idempotente)."

    def handle(self, *args: Any, **opciones: Any) -> None:
        r = sembrar_entidades()
        self.stdout.write(
            self.style.SUCCESS(
                f"Territorio base: {r.creadas} entidades creadas, {r.actualizadas} actualizadas"
            )
        )
