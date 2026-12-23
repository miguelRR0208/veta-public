"""Conversión de valores leídos de un archivo a números exactos (RT-18, `valor_ilegible`; R11).

Acepta los formatos comunes de las fuentes («45.6%», «45,6», «1 681 468», «1,681,468.25»,
«1.681.468,25») y los nulos que cada fuente declara. Lo que no se puede leer sin adivinar es ilegible:
«1,234» puede ser mil doscientos o uno coma dos, así que no se interpreta.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

# Nulos declarados por el INEGI: «NA» no aplica o no disponible, «N/D» no disponible, «*» reservado por
# confidencialidad (ITER: localidades de 1 o 2 viviendas). La marca va al dominio D-38.
NULOS_INEGI: Mapping[str, str | None] = {"NA": None, "N/D": None, "*": "reservado"}

_ESPACIOS = "[  ]"
_MILES_CON_ESPACIO = re.compile(rf"-?\d{{1,3}}({_ESPACIOS}\d{{3}})+([.,]\d+)?")
_NUMERO = re.compile(r"-?\d+(\.\d+)?")
_COMA_DECIMAL = re.compile(r"-?\d+,\d+")
_MILES_CON_COMA = re.compile(r"-?\d{1,3}(,\d{3})+")
_MILES_COMA_DECIMAL_PUNTO = re.compile(r"-?\d{1,3}(,\d{3})+\.\d+")
_MILES_PUNTO_DECIMAL_COMA = re.compile(r"-?\d{1,3}(\.\d{3})+,\d+")


@dataclass(frozen=True)
class Lectura:
    valor: Decimal | None
    legible: bool
    marca: str | None = None


_ILEGIBLE = Lectura(None, False)


def _normalizar(texto: str) -> str | None:
    """Devuelve el número con punto decimal y sin separadores de miles, o None si es ambiguo."""
    s = texto
    if re.search(_ESPACIOS, s):
        if not _MILES_CON_ESPACIO.fullmatch(s):
            return None
        s = re.sub(_ESPACIOS, "", s)
    tiene_coma, tiene_punto = "," in s, "." in s
    if tiene_coma and tiene_punto:
        if _MILES_COMA_DECIMAL_PUNTO.fullmatch(s):
            return s.replace(",", "")
        if _MILES_PUNTO_DECIMAL_COMA.fullmatch(s):
            return s.replace(".", "").replace(",", ".")
        return None
    if tiene_coma:
        if _MILES_CON_COMA.fullmatch(s):
            # Con un solo grupo («1,234») no se sabe si la coma es de miles o decimal.
            return s.replace(",", "") if s.count(",") > 1 else None
        if _COMA_DECIMAL.fullmatch(s):
            return s.replace(",", ".")
        return None
    return s


def convertir(texto: str | None, nulos: Mapping[str, str | None] = NULOS_INEGI) -> Lectura:
    limpio = (texto or "").strip()
    if not limpio:
        return Lectura(None, True)
    if limpio in nulos:
        return Lectura(None, True, nulos[limpio])
    normalizado = _normalizar(limpio.removesuffix("%").strip())
    if normalizado is None or not _NUMERO.fullmatch(normalizado):
        return _ILEGIBLE
    return Lectura(Decimal(normalizado), True)
