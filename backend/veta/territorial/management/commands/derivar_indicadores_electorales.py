"""Escribe los indicadores del ámbito «Electoral y político» desde los resultados (C-25)."""

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from veta.territorial.adaptadores.orm.repositorio_indicadores_electorales import (
    RepositorioIndicadoresElectoralesOrm,
)
from veta.territorial.aplicacion.derivar_indicadores_electorales import derivar_indicadores_electorales


class Command(BaseCommand):
    help = (
        "Participación 2021 y 2024 y lista nominal 2024 por municipio, desde los resultados del IEEZ (C-25)."
    )

    def handle(self, *args: Any, **opciones: Any) -> None:
        with transaction.atomic():
            informe = derivar_indicadores_electorales(RepositorioIndicadoresElectoralesOrm())
        for clave, resultado in informe.items():
            self.stdout.write(f"{clave}: {resultado}")
