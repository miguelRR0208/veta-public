"""Siembra de las 32 entidades (catálogo base del INEGI, sin geometría) y validación de la llave de campaña.

Las entidades existen antes de cargar cualquier archivo: una campaña apunta a su entidad (ADR-035) y el
modelo está hecho para 32 estados (ADR-016). Su geometría la pone después el Marco Geoestadístico.
Nombres: catálogo de áreas geoestadísticas estatales del Marco Geoestadístico 2025 del INEGI.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import connection, transaction

from veta.territorial.dominio.claves import nivel_de_clave, normalizar_nombre

from .territorio import Entidad, Territorio

RUTA_ENTIDADES = Path(settings.BASE_DIR) / "catalogos" / "entidades.csv"
RESTRICCION_CAMPANA = "campana_cve_ent_en_oro_entidad"


@dataclass(frozen=True)
class ResultadoSiembra:
    creadas: int
    actualizadas: int


def sembrar_entidades(ruta: Path = RUTA_ENTIDADES) -> ResultadoSiembra:
    with ruta.open(encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    creadas = actualizadas = 0
    with transaction.atomic():
        for fila in filas:
            cve_ent, nombre = fila["cve_ent"].strip(), fila["nombre"].strip()
            if nivel_de_clave(cve_ent) != "entidad":
                raise ValueError(f"«{cve_ent}» no es una clave de entidad")
            territorio, creada = Territorio.objects.get_or_create(
                cvegeo=cve_ent,
                defaults={
                    "nivel_id": "entidad",
                    "nombre": nombre,
                    "nombre_normalizado": normalizar_nombre(nombre),
                },
            )
            if not creada and territorio.nombre != nombre:
                Territorio.objects.filter(pk=territorio.pk).update(
                    nombre=nombre, nombre_normalizado=normalizar_nombre(nombre)
                )
                actualizadas += 1
            Entidad.objects.get_or_create(territorio=territorio, defaults={"cve_ent": cve_ent})
            creadas += int(creada)
        validar_restriccion_campana()
    return ResultadoSiembra(creadas, actualizadas)


def validar_restriccion_campana() -> None:
    """La llave de campana.campana.cve_ent se creó sin validar lo existente (NOT VALID); con las entidades ya
    sembradas, se valida. Validar una restricción ya válida no hace nada."""
    with connection.cursor() as cursor:
        cursor.execute(f"ALTER TABLE campana.campana VALIDATE CONSTRAINT {RESTRICCION_CAMPANA}")
