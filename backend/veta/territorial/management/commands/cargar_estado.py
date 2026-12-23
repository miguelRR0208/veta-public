"""Siembra la estructura de «Mi estado»: temas, subtemas, tarjetas y series (idempotente; ADR-043).

Lo corre `migrar`, después de `cargar_indicadores`: cada serie apunta a una variable del catálogo.
"""

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from veta.territorial.adaptadores.orm.consultas_estado import LectorEstadoOrm
from veta.territorial.adaptadores.orm.repositorio_lecturas_estado import RepositorioLecturasOrm
from veta.territorial.adaptadores.orm.semillas_estado import cargar_estado
from veta.territorial.aplicacion.lecturas_estado import actualizar_lecturas


class Command(BaseCommand):
    help = "Carga o actualiza la estructura de la pantalla «Mi estado» desde backend/catalogos/estado."

    def handle(self, *args: Any, **opciones: Any) -> None:
        r = cargar_estado()
        # E13, sesión 6: una plantilla nueva o cambiada propone su oración (queda por revisar).
        with transaction.atomic():  # la oración, su bitácora y su aviso quedan juntos o no quedan
            por_revisar = actualizar_lecturas(lector=LectorEstadoOrm(), repo=RepositorioLecturasOrm())
        self.stdout.write(
            self.style.SUCCESS(
                f"Mi estado: {r.creados} creados, {r.actualizados} actualizados; "
                f"{por_revisar} oraciones por revisar"
            )
        )
