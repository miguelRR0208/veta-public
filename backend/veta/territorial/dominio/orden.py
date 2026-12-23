"""Orden y visibilidad de los ámbitos según la configuración de la campaña (RF-G-05, RF-M1-02).

Primero los ámbitos que la campaña configuró como visibles, en su orden; después, los que no configuró, en el
orden del catálogo. Los que la campaña ocultó no aparecen. Sin configuración, queda el orden del catálogo.
"""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ConfiguracionAmbito:
    clave: str
    orden: int
    visible: bool = True


def ordenar_ambitos(catalogo: Sequence[str], configuracion: Sequence[ConfiguracionAmbito]) -> list[str]:
    existentes = set(catalogo)
    configurados = {c.clave for c in configuracion}
    visibles = sorted(
        (c for c in configuracion if c.visible and c.clave in existentes), key=lambda c: (c.orden, c.clave)
    )
    return [c.clave for c in visibles] + [clave for clave in catalogo if clave not in configurados]
