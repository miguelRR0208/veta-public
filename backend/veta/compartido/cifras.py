"""Cifras para leer y la regla «ningún número sin sustento» (R11; E5). Puro, sin Django.

Lo comparten `territorial` (lo que destaca, datos citables) y `hallazgos` (oraciones de las reglas, cifras
titulares): las dos partes dicen la misma cifra de la misma forma y revisan los números con el mismo criterio.

- `cifra`: entera si es entera; si no, un decimal (dos si es menor que 1). Separador de miles (coma)
  solo desde cinco cifras, como pide la norma del español: así un año nunca sale «2,014».
- `numeros_sin_sustento`: los números de un texto que no aparecen en los textos tomados de la evidencia.
- `frase_cifra`: la frase de un dato citable (RF-M1-11), con su comparación en el tiempo si hay periodo
  anterior en la misma metodología, y los textos de los que sale cada número.
"""

import re
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

UNIDADES = {
    "porcentaje": " %",
    "tasa_100mil": " por cada 100 mil habitantes",
    "pesos": " pesos",
    "personas": " personas",
    "hectareas": " ha",
    "anios": " años",
}

_NUMERO = re.compile(r"\d+(?:[.,]\d+)*")


def cifra(valor: Decimal) -> str:
    if valor == valor.to_integral_value():
        redondo = valor.quantize(Decimal(1))
    else:
        paso = Decimal("0.01") if abs(valor) < 1 else Decimal("0.1")
        redondo = valor.quantize(paso, rounding=ROUND_HALF_UP)
    return f"{redondo:,}" if abs(redondo) >= 10_000 else f"{redondo}"


def sufijo(unidad: str) -> str:
    return UNIDADES.get(unidad, "")


def numeros(texto: str) -> list[str]:
    """Los números de un texto, sin separador de miles («1,234.5» → «1234.5»); las fechas dan sus partes."""
    return [n.replace(",", "") for n in _NUMERO.findall(texto)]


def numeros_sin_sustento(oracion: str, valores: Mapping[str, str]) -> list[str]:
    """Los números de la oración que no aparecen en los valores tomados de la evidencia."""
    disponibles = {n for v in valores.values() for n in numeros(v)}
    return [n for n in numeros(oracion) if n not in disponibles]


def frase_cifra(
    *,
    territorio: str,
    indicador: str,
    unidad: str,
    valor: Decimal,
    periodo: str,
    fuente: str,
    anterior: tuple[Decimal, str] | None = None,
) -> tuple[str, dict[str, str]]:
    """La frase de un dato citable y los textos de su evidencia (para revisar otra redacción)."""
    u = sufijo(unidad)
    valores = {
        "territorio": territorio,
        "indicador": indicador,
        "valor": cifra(valor),
        "periodo": periodo,
        "fuente": fuente,
    }
    if anterior is None:
        return f"En {territorio}, «{indicador}» es de {cifra(valor)}{u} en {periodo} ({fuente}).", valores
    antes, periodo_anterior = anterior
    valores |= {"anterior": cifra(antes), "periodo_anterior": periodo_anterior}
    frase = (
        f"En {territorio}, «{indicador}» pasó de {cifra(antes)}{u} en {periodo_anterior} a {cifra(valor)}{u} "
        f"en {periodo} ({fuente})."
    )
    return frase, valores
