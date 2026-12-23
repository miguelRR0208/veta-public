"""Datos citables (`oro.dato_citable`; RF-M1-11; E5, decisión AD). Puro, sin Django.

Una cifra oficial única por tema y territorio, con una frase generada desde el valor (y su periodo anterior
en la misma metodología, si lo hay) que una persona revisa antes de que se use (R7). La persona puede
redactarla de otra forma, pero sin cifras que no estén en el dato (R11).
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal

from veta.compartido.cifras import numeros_sin_sustento
from veta.compartido.destacados import confianza_dato


class DatoNoCitable(ValueError):
    pass


def validar_valor(cv: Decimal | None, marcas: Iterable[str]) -> None:
    if confianza_dato(cv, marcas) is None:
        raise DatoNoCitable("El valor tiene precisión baja (CV de 30 % o más): no se cita como cifra oficial")


def validar_frase(frase: str, valores: Mapping[str, str]) -> str:
    limpia = " ".join(frase.split())
    if not limpia:
        raise DatoNoCitable("La frase no puede ir vacía")
    sueltos = numeros_sin_sustento(limpia, valores)
    if sueltos:
        raise DatoNoCitable(f"La frase tiene números que no están en el dato: {sueltos}")
    return limpia
