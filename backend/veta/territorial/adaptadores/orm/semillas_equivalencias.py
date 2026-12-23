"""Siembra idempotente de equivalencias de claves externas (E7, Sesión 2, RT-14, IC-15).

Lee `backend/catalogos/equivalencias_banxico.csv` (58 series municipales SE43616-SE43673 más el
total estatal SE29701) y `backend/catalogos/equivalencias_ran.csv` (núcleos agrarios; sin filas
todavía: no hay lista de núcleos en el repo y su equivalencia queda pendiente, no se inventa).

Una equivalencia es (sistema, clave_externa, vigente_desde) única: si la fila ya existe con otro
territorio o método, se actualiza; si el territorio no existe en `oro.territorio`, la carga se
detiene nombrándolo (una serie no puede apuntar a un municipio que no está sembrado).
"""

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from django.conf import settings

_CATALOGOS = Path(settings.BASE_DIR) / "catalogos"
COLUMNAS = ("sistema", "clave_externa", "territorio_clave", "territorio_nombre", "vigente_desde", "metodo")
METODOS = ("oficial", "por_nombre_revisado")
ARCHIVOS = ("equivalencias_banxico.csv", "equivalencias_ran.csv")

_CLAVE_EXTERNA = re.compile(r"[A-Z]+\d+")
_CLAVE_TERRITORIO = re.compile(r"\d{2}|\d{5}")


@dataclass(frozen=True)
class EquivalenciaSembrada:
    sistema: str
    clave_externa: str
    territorio_clave: str
    territorio_nombre: str
    vigente_desde: date
    metodo: str


def leer(nombre: str, ruta: Path | None = None) -> list[EquivalenciaSembrada]:
    """Filas de la semilla, validadas: columnas fijas, clave externa y territorio con su forma."""
    ruta = ruta or _CATALOGOS / nombre
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if tuple(lector.fieldnames or ()) != COLUMNAS:
            raise ValueError(f"{ruta.name}: las columnas deben ser exactamente {', '.join(COLUMNAS)}")
        filas = [{k: (v or "").strip() for k, v in fila.items()} for fila in lector]
    salida: list[EquivalenciaSembrada] = []
    for fila in filas:
        if not fila["sistema"]:
            raise ValueError(f"{ruta.name}: una fila no trae sistema")
        if not _CLAVE_EXTERNA.fullmatch(fila["clave_externa"]):
            raise ValueError(f"La clave externa «{fila['clave_externa']}» no tiene la forma esperada")
        if not _CLAVE_TERRITORIO.fullmatch(fila["territorio_clave"]):
            raise ValueError(
                f"La clave de territorio «{fila['territorio_clave']}» no es de 2 ni de 5 dígitos"
            )
        if fila["metodo"] not in METODOS:
            raise ValueError(f"El método «{fila['metodo']}» no es uno de {sorted(METODOS)}")
        try:
            vigente = date.fromisoformat(fila["vigente_desde"])
        except ValueError:
            raise ValueError(f"La fecha «{fila['vigente_desde']}» no es AAAA-MM-DD") from None
        salida.append(
            EquivalenciaSembrada(
                sistema=fila["sistema"],
                clave_externa=fila["clave_externa"],
                territorio_clave=fila["territorio_clave"],
                territorio_nombre=fila["territorio_nombre"],
                vigente_desde=vigente,
                metodo=fila["metodo"],
            )
        )
    if len({(f.sistema, f.clave_externa) for f in salida}) != len(salida):
        raise ValueError(f"{ruta.name}: hay claves externas repetidas")
    return salida


def cargar_equivalencias() -> dict[str, int]:
    """Siembra las equivalencias de los dos archivos; devuelve cuántas se crearon por archivo."""
    # Importación tardía: `leer` es puro y se prueba sin Django; solo la carga toca el ORM.
    from django.db import transaction

    from .territorio import EquivalenciaClave, Territorio

    creadas: dict[str, int] = {}
    with transaction.atomic():
        for nombre in ARCHIVOS:
            nuevas = 0
            for fila in leer(nombre):
                territorio = Territorio.objects.filter(cvegeo=fila.territorio_clave).first()
                if territorio is None:
                    raise ValueError(
                        f"{fila.sistema}:{fila.clave_externa} apunta al territorio "
                        f"«{fila.territorio_clave}» ({fila.territorio_nombre}), que no está sembrado"
                    )
                _, creado = EquivalenciaClave.objects.update_or_create(
                    sistema=fila.sistema,
                    clave_externa=fila.clave_externa,
                    vigente_desde=fila.vigente_desde,
                    defaults={"territorio": territorio, "metodo": fila.metodo},
                )
                nuevas += int(creado)
            creadas[nombre] = nuevas
    return creadas
