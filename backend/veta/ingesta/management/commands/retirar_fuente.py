"""Retira una fuente removible con su linaje (RT-16, caso Ookla).

Sin `--confirmar` solo lista lo que depende de ella. Con `--confirmar <clave>` la retira: borra su plata y sus
archivos de bronce, deja sus versiones como `retirada` y cada módulo borra lo suyo (evento `fuente.retirada`).
"""

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from veta.ingesta.adaptadores.orm.repositorio_retiro import RepositorioRetiroOrm, borrar_de_bronce
from veta.ingesta.aplicacion.retiro import RetiroInvalido, listar_dependencias, retirar_fuente


class Command(BaseCommand):
    help = "Lista lo que depende de una fuente removible y, con --confirmar, la retira (RT-16)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("fuente", help="Clave de la fuente (F-nn)")
        parser.add_argument("--confirmar", default="", help="Escribe otra vez la clave para retirarla")

    def handle(self, *args: Any, **opciones: Any) -> None:
        clave = str(opciones["fuente"])
        repo = RepositorioRetiroOrm()
        try:
            if not opciones["confirmar"]:
                dependencias = listar_dependencias(clave, repo=repo)
                self.stdout.write(json.dumps(dependencias.__dict__, ensure_ascii=False, indent=2))
                self.stdout.write("Nada se retiró. Para retirarla: --confirmar " + clave)
                return
            dependencias = retirar_fuente(
                clave,
                confirmacion=str(opciones["confirmar"]),
                usuario_id=None,
                repo=repo,
                borrar_archivo=borrar_de_bronce,
                transaccion=transaction.atomic,
                al_confirmar=transaction.on_commit,
            )
        except RetiroInvalido as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"{clave} retirada: {len(dependencias.versiones)} versiones")
