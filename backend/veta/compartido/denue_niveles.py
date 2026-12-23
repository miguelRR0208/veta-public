"""Niveles de actividad del DENUE: cómo contar un área sin duplicar (E7, Sesión 3, R4, R11). Puro, sin Django.

El método `Cuantificar` del DENUE, con la actividad «0» (todas), no devuelve una fila por área sino
**todos los niveles de la jerarquía a la vez**: sector (2 dígitos), subsector (3), rama (4)… Cada
establecimiento aparece una vez en cada nivel. Verificado con la API el 8 nov 2026 en Fresnillo
(32010): 23 sectores, 97 subsectores y 316 ramas suman 10,422 cada nivel. Sumar todas las filas habría
dado el triple.

La regla es una sola para el revisor (ingesta) y la consolidación (territorial): el total del área es
el del nivel de sector, y cada nivel más fino que la respuesta traiga debe sumar lo mismo. Si no, la
respuesta no cuadra y no se cuenta nada (R11: nunca se inventa ni se duplica una cifra).
"""

from collections.abc import Mapping
from decimal import Decimal

NIVEL_SECTOR = 2
NIVEL_MAXIMO = 6  # la clase, de 6 dígitos


def nivel_de_actividad(actividad: str) -> int:
    """El nivel de una clave de actividad, que es su longitud: 2 sector, 3 subsector, 4 rama…"""
    if not actividad.isdigit() or not NIVEL_SECTOR <= len(actividad) <= NIVEL_MAXIMO:
        raise ValueError(f"la actividad «{actividad}» no es una clave de 2 a 6 dígitos")
    return len(actividad)


def total_del_area[T: (int, Decimal)](area: str, por_nivel: Mapping[int, T]) -> T:
    """El total de un área: el del nivel de sector, si todos los niveles presentes suman lo mismo."""
    if NIVEL_SECTOR not in por_nivel:
        raise ValueError(
            f"el área {area} no trae el nivel de sector (clave de 2 dígitos): "
            "sin él no se puede contar sin duplicar"
        )
    total = por_nivel[NIVEL_SECTOR]
    for nivel, suma in sorted(por_nivel.items()):
        if suma != total:
            raise ValueError(
                f"los niveles de actividad del área {area} no cuadran: el sector suma {total} y el "
                f"nivel de {nivel} dígitos suma {suma}; no se cuenta nada hasta entender la respuesta"
            )
    return total
