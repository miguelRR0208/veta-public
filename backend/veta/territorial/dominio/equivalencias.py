"""Puerta de equivalencias de claves externas (E7, Sesión 2, RT-14, IC-15).

La regla vive en `veta.compartido.equivalencias` (pura, sin Django): la usan ingesta (el procesador
Banxico) y territorial (sus equivalencias sembradas en oro). Este módulo solo la reexporta para que
el código que ya la importaba desde aquí siga funcionando.
"""

from veta.compartido.equivalencias import SerieSinEquivalencia, exigir_equivalencias

__all__ = ["SerieSinEquivalencia", "exigir_equivalencias"]
