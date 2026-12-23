"""Reglas de un indicador del registro canónico (IC-14).

- La clave es la del catálogo (`I-nnn`) o la del catálogo más la variable publicada (`I-001.POBFEM`): una
  fila por variable, agrupadas por `clave_catalogo` (decisión del 3 nov).
- Todo porcentaje o tasa dice sobre qué universo se calcula (R11): sin denominador no se publica.
"""

import re

_CLAVE = re.compile(r"I-\d{3}(?:\.[A-Z0-9_]+)?")
_CON_DENOMINADOR = {"porcentaje", "tasa_100mil"}


class IndicadorInvalido(ValueError):
    pass


def validar_indicador(
    *,
    clave: str,
    clave_catalogo: str,
    nombre: str,
    definicion: str,
    unidad: str,
    denominador: str | None,
) -> None:
    if not _CLAVE.fullmatch(clave):
        raise IndicadorInvalido(f"La clave «{clave}» no es I-nnn ni I-nnn.VARIABLE")
    if clave.split(".", 1)[0] != clave_catalogo:
        raise IndicadorInvalido(f"La clave del catálogo «{clave_catalogo}» no es el prefijo de «{clave}»")
    for campo, valor in (("nombre", nombre), ("definicion", definicion)):
        if not valor.strip():
            raise IndicadorInvalido(f"El indicador {clave} no tiene {campo}")
    if unidad in _CON_DENOMINADOR and not (denominador or "").strip():
        raise IndicadorInvalido(f"El indicador {clave} es {unidad} y no dice su denominador (R11)")
