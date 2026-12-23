"""Siembra equivalencias de claves externas (idempotente).

Se corre a mano, con el rol dueño, **después** de cargar el Marco Geoestadístico (los 58 municipios):
cada equivalencia apunta a un territorio que ya debe existir, y si falta uno se detiene. Por eso NO
lo corre `migrar`: `cargar_territorio_base` solo siembra las 32 entidades, y en una base nueva
`migrar` fallaría (y `web` espera a que `migrar` termine bien). La de Banxico trae las 58 series
municipales y el total estatal; la serie SE43674 («No identificado») no es un municipio y no se
siembra (la lee aparte el procesador). La del RAN está vacía todavía (no hay lista de núcleos en el
repo) y se siembra cuando la haya.
Uso (con el atajo `dc`): dc run --rm --no-deps -e VETA_DB_ROL=owner web python manage.py cargar_equivalencias
"""

from typing import Any

from django.core.management.base import BaseCommand

from veta.territorial.adaptadores.orm.semillas_equivalencias import cargar_equivalencias


class Command(BaseCommand):
    help = "Carga o actualiza equivalencias de claves externas desde backend/catalogos."

    def handle(self, *args: Any, **opciones: Any) -> None:
        creadas = cargar_equivalencias()
        self.stdout.write(
            self.style.SUCCESS(
                "Equivalencias: " + ", ".join(f"{archivo}: {n} creadas" for archivo, n in creadas.items())
            )
        )
