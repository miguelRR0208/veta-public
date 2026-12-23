"""Leyenda del mapa por cuantiles (quintiles por omisión): dónde cae cada municipio respecto a los demás.

Cuantil por rango más cercano: el corte k de n clases es el valor que ocupa el lugar ⌈k·N/n⌉ de los datos
ordenados. Cada corte es el límite superior (inclusivo) de su clase. Si hay valores repetidos, los cortes
iguales se juntan y quedan menos clases: nunca se inventan límites que los datos no tienen (R11). Los
vacíos (la fuente no publicó la cifra) no cuentan. Los colores los pone la interfaz.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from math import ceil

CLASES_POR_OMISION = 5


@dataclass(frozen=True)
class Leyenda:
    minimo: Decimal | None
    cortes: tuple[Decimal, ...]


def cortes_cuantiles(valores: Iterable[Decimal | None], clases: int = CLASES_POR_OMISION) -> Leyenda:
    if clases < 1:
        raise ValueError(f"Las clases deben ser al menos 1 (llegó {clases})")
    datos = sorted(v for v in valores if v is not None)
    if not datos:
        return Leyenda(minimo=None, cortes=())
    cortes: list[Decimal] = []
    for k in range(1, clases + 1):
        corte = datos[ceil(k * len(datos) / clases) - 1]
        if not cortes or corte > cortes[-1]:
            cortes.append(corte)
    return Leyenda(minimo=datos[0], cortes=tuple(cortes))


def clase_de(valor: Decimal | None, leyenda: Leyenda) -> int | None:
    """Índice de la clase (0 = la de valores más bajos); vacío si no hay valor o no hay leyenda."""
    if valor is None or not leyenda.cortes:
        return None
    for indice, corte in enumerate(leyenda.cortes):
        if valor <= corte:
            return indice
    return len(leyenda.cortes) - 1
