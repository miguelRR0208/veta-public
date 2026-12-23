"""Rangos de bytes de HTTP (RFC 9110, §14): MapLibre lee los PMTiles por partes.

Solo un rango por petición (lo que piden los lectores de PMTiles); varios rangos se rechazan.
"""

import re

_RANGO = re.compile(r"bytes=(\d*)-(\d*)")


class RangoInvalido(ValueError):
    """El rango no se puede atender: la respuesta es 416."""


def rango_pedido(cabecera: str | None, tamano: int) -> tuple[int, int] | None:
    """Primer y último byte (inclusivos) pedidos; vacío si no se pidió rango."""
    if cabecera is None:
        return None
    coincidencia = _RANGO.fullmatch(cabecera.strip())
    if coincidencia is None or tamano <= 0:
        raise RangoInvalido(f"Rango no atendible: «{cabecera[:60]}»")
    inicio, fin = coincidencia.groups()
    if inicio == "" and fin == "":
        raise RangoInvalido("Rango vacío")
    if inicio == "":  # sufijo: los últimos N bytes
        largo = int(fin)
        if largo == 0:
            raise RangoInvalido("Sufijo de cero bytes")
        return max(tamano - largo, 0), tamano - 1
    primero = int(inicio)
    ultimo = tamano - 1 if fin == "" else min(int(fin), tamano - 1)
    if primero >= tamano or primero > ultimo:
        raise RangoInvalido(f"Rango fuera del archivo: {cabecera[:60]}")
    return primero, ultimo
