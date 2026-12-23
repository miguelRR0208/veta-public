"""Lectura de la semilla versionada de presentación «sin dato» / estatal (E7, Sesión 1).

`backend/catalogos/sin_dato_municipal.csv` dice, por indicador V1, cómo se presenta en la ficha cuando
no hay cifra municipal: `sin_dato` (con su motivo, obligatorio) o `estatal` (el indicador solo existe a
nivel estatal y se muestra como dato estatal, Q10). La Sesión 2 la lee para la ficha; este commit solo
la siembra y la valida. Nada de negocio (prioridad, notas) va en el CSV. El nombre y el ámbito van en
la semilla para que la ficha los muestre sin tocar el lector de lectura (RT-05: la ficha no inventa
nombres de indicadores que no están en oro).
"""

import csv
import re
from pathlib import Path

from django.conf import settings

_CATALOGOS = Path(settings.BASE_DIR) / "catalogos"
COLUMNAS = ("indicador", "nombre", "ambito", "presentacion", "motivo", "fuente")
PRESENTACIONES = ("sin_dato", "estatal")
RUTA = _CATALOGOS / "sin_dato_municipal.csv"

_INDICADOR = re.compile(r"I-\d{3}")


def leer(ruta: Path | None = None) -> list[dict[str, str]]:
    """Filas de la semilla, validadas: columnas fijas, indicador `I-nnn`, presentación cerrada."""
    ruta = ruta or RUTA
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if tuple(lector.fieldnames or ()) != COLUMNAS:
            raise ValueError(f"{ruta.name}: las columnas deben ser exactamente {', '.join(COLUMNAS)}")
        filas = [{k: (v or "").strip() for k, v in fila.items()} for fila in lector]
    for fila in filas:
        if not _INDICADOR.fullmatch(fila["indicador"]):
            raise ValueError(f"El indicador «{fila['indicador']}» no es I-nnn")
        if not fila["nombre"]:
            raise ValueError(f"El indicador {fila['indicador']} no tiene nombre")
        if not fila["ambito"]:
            raise ValueError(f"El indicador {fila['indicador']} no tiene ámbito")
        if fila["presentacion"] not in PRESENTACIONES:
            raise ValueError(
                f"La presentación «{fila['presentacion']}» no es una de {sorted(PRESENTACIONES)}"
            )
        if not fila["motivo"]:
            raise ValueError(f"El indicador {fila['indicador']} no tiene motivo")
        if not fila["fuente"]:
            raise ValueError(f"El indicador {fila['indicador']} no tiene fuente")
    return filas
