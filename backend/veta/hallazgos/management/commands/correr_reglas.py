"""Corre las reglas del motor de hallazgos en una campaña (E5). Herramienta de mantenimiento.

Uso (dentro del contenedor web):
    docker compose exec web python manage.py correr_reglas --campana <id>
    docker compose exec web python manage.py correr_reglas --campana <id> --familia datos --hoy 2026-11-05
    docker compose exec web python manage.py correr_reglas --campana <id> --caducar

La operación normal no lo necesita: las reglas corren solas al subir indicadores o el paquete del discurso y
cada noche. Es seguro repetirlo: lo que ya está no se duplica (los hallazgos quedan siempre en borrador).
"""

from datetime import date
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm
from veta.hallazgos.aplicacion.motor import FAMILIAS, caducar_vencidos, correr_reglas
from veta.plataforma.aplicacion import seguridad


class Command(BaseCommand):
    help = "Corre las reglas del motor de hallazgos en una campaña (siempre en borrador)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--campana", type=int, required=True, help="Id de la campaña")
        parser.add_argument("--familia", choices=FAMILIAS, action="append", help="datos o discurso (ambas)")
        parser.add_argument("--hoy", type=date.fromisoformat, help="Fecha de la corrida (AAAA-MM-DD)")
        parser.add_argument("--caducar", action="store_true", help="Además, caduca lo vencido")

    def handle(self, *args: Any, **opciones: Any) -> None:
        campana = opciones["campana"]
        hoy = opciones["hoy"] or timezone.localdate()
        repo = RepositorioMotorOrm()
        with seguridad.con_contexto(None, [campana]), transaction.atomic():
            r = correr_reglas(campana, repo=repo, hoy=hoy, familias=opciones["familia"] or FAMILIAS)
            if r is None:
                raise CommandError(f"La campaña {campana} no existe")
            caducados = caducar_vencidos(campana, repo=repo, hoy=hoy) if opciones["caducar"] else []
        por_regla = ", ".join(f"{k} {v}" for k, v in sorted(r.por_regla.items())) or "ninguno"
        self.stdout.write(
            f"Campaña {campana}, {hoy}: creados {r.creados} ({por_regla}), reemplazados {r.reemplazados}, "
            f"sin sustento {r.sin_sustento}, caducados por fecha {len(caducados)}."
        )
