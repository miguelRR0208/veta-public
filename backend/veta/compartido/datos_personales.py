"""Detección y retiro de datos personales en textos del sistema (R9, RT-07, ADR-029).

Lo usan la bitácora (detalle), el outbox (carga) y el registro técnico. No es un anonimizador del discurso
(eso es ADR-033, E10): solo atrapa patrones que nunca deberían aparecer en registros del sistema.

Patrones: CURP, RFC de persona o empresa, correo electrónico y teléfono de 10 dígitos (con o sin +52 y
separadores). Las claves territoriales (5 o 9 dígitos), fechas y huellas hexadecimales no se confunden.
"""

import re
from typing import Any

MARCA = "[dato personal retirado]"

_PATRONES = [
    re.compile(r"\b[A-Z][AEIOUX][A-Z]{2}\d{6}[HM][A-Z]{5}[A-Z0-9]\d\b"),  # CURP
    re.compile(r"\b[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}\b"),  # RFC
    re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),  # correo
    # Teléfono: exactamente 10 dígitos (3-3-4 o 2-4-4), con o sin +52 y separadores.
    re.compile(r"(?<![\w])(?:\+?52[\s.-]?)?(?:\d{3}[\s.-]?\d{3}|\d{2}[\s.-]?\d{4})[\s.-]?\d{4}(?![\w])"),
]


def _sustituir(texto: str) -> str:
    for patron in _PATRONES:
        texto = patron.sub(MARCA, texto)
    return texto


def contiene_dato_personal(texto: str) -> bool:
    return any(p.search(texto) for p in _PATRONES)


def retirar_datos_personales(texto: str) -> str:
    return _sustituir(texto)


def limpiar_estructura(valor: Any) -> Any:
    """Copia de una estructura JSON con los textos limpios. Las llaves y los no-textos no se tocan."""
    if isinstance(valor, str):
        return _sustituir(valor)
    if isinstance(valor, dict):
        return {llave: limpiar_estructura(v) for llave, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [limpiar_estructura(v) for v in valor]
    return valor
