"""Siembra la configuración del verificador de cifras y de las series de encuestas (E8).

Idempotente: solo crea lo que falta (ligas cifra–indicador, periodos con nombre, escenarios, grupos de métrica
y vínculos candidato–partido); lo editado en el panel no se toca. Correr después de `cargar_indicadores` y de
`sembrar_recoleccion` (los vínculos necesitan a los actores).
"""

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand

from veta.entorno.adaptadores.tareas.verificacion import sembrar_verificacion
from veta.plataforma.aplicacion import operacion


class Command(BaseCommand):
    help = "Siembra las ligas de cifras, periodos, escenarios, métricas y vínculos candidato–partido (E8)"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--carpeta", help="Otra carpeta de semillas (por omisión, catalogos/discurso)")

    def handle(self, *args: Any, **opciones: Any) -> None:
        base = Path(opciones["carpeta"]) if opciones.get("carpeta") else None
        r = sembrar_verificacion(base)
        detalle = {
            "ligas": r.ligas,
            "periodos": r.periodos,
            "escenarios": r.escenarios,
            "metricas": r.metricas,
            "vinculos": r.vinculos,
            "vinculos_sin_actor": r.vinculos_sin_actor,
            "postulaciones": r.postulaciones,
            "postulaciones_sin_encuesta": r.postulaciones_sin_encuesta,
        }
        operacion.registrar_en_bitacora("alta", objeto_tipo="semilla_verificacion", detalle=detalle)
        for clave, valor in detalle.items():
            self.stdout.write(f"{clave}: {valor}")
