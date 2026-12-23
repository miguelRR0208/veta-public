"""Coordenadas en grados, minutos y segundos, como las publica el ITER 2020 del INEGI («103°05'28.284" W»).

Se convierten a grados decimales exactos (Decimal): grados + minutos/60 + segundos/3600, negativos al oeste
y al sur. Lo que no tiene esa forma, o trae minutos o segundos de 60 o más, es ilegible (R11).
"""

import re
from decimal import Decimal

_DMS = re.compile(r"(\d{1,3})°(\d{1,2})'(\d{1,2}(?:\.\d+)?)\"\s*([NSEW])")


class CoordenadaIlegible(ValueError):
    pass


def dms_a_decimal(texto: str | None) -> Decimal | None:
    limpio = (texto or "").strip()
    if not limpio:
        return None
    coincidencia = _DMS.fullmatch(limpio)
    if coincidencia is None:
        raise CoordenadaIlegible(f"«{limpio}» no es una coordenada en grados, minutos y segundos")
    grados, minutos, segundos, hemisferio = coincidencia.groups()
    minutos_d, segundos_d = Decimal(minutos), Decimal(segundos)
    if minutos_d >= 60 or segundos_d >= 60:
        raise CoordenadaIlegible(f"«{limpio}» tiene minutos o segundos de 60 o más")
    valor = Decimal(grados) + minutos_d / 60 + segundos_d / 3600
    return -valor if hemisferio in "WS" else valor
