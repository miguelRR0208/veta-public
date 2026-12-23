"""Mide las propuestas automáticas de números contra los resultados ya registrados (E8, sesión 6).

Para cada encuesta vigente con nota (y estudio, si lo tiene) propone sin ver los resultados y compara: cuántos
resultados tienen su valor escrito en lo leído (techo), cuántos acierta con actor y valor, cuántos además con
la métrica, y qué parte de lo propuesto acierta. El total se compara con el piso de `medicion_propuestas.csv`.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.propuestas import servicios
from veta.entorno.aplicacion.propuestas_encuesta import medir
from veta.entorno.dominio.propuestas_encuesta import Medicion


def _linea(nombre: str, m: Medicion) -> str:
    return (
        f"{nombre}: {m.resultados} resultados, {m.en_fuente} escritos en la fuente; "
        f"actor y valor {m.aciertos_valor} ({m.cobertura_valor}), con métrica {m.aciertos_metrica} "
        f"({m.cobertura_metrica}); {m.propuestas} propuestas, {m.propuestas_acertadas} acertadas "
        f"({m.precision}), {m.sin_actor} sin actor"
    )


class Command(BaseCommand):
    help = "Mide las propuestas de números de las encuestas contra los resultados registrados (E8)"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--detalle", action="store_true", help="Lista los resultados que no se propusieron"
        )
        parser.add_argument("--estricto", action="store_true", help="Falla si el total queda bajo el piso")

    def handle(self, *args: Any, **opciones: Any) -> None:
        informe = medir(servicios(), semillas.piso_propuestas())
        for clave, m in informe.por_encuesta:
            self.stdout.write(_linea(clave, m))
            if opciones["detalle"]:
                for r in m.faltantes:
                    self.stdout.write(f"    falta {r.actor} {r.metrica} {r.valor.normalize():f}")
        self.stdout.write(_linea("TOTAL", informe.total))
        for falta in informe.bajo_el_piso:
            self.stdout.write(self.style.WARNING(f"bajo el piso: {falta}"))
        if informe.bajo_el_piso and opciones["estricto"]:
            raise CommandError("Las propuestas quedaron bajo el piso de medicion_propuestas.csv")
