"""Agregación de localidad a municipio (E7, Sesión 1).

Las cifras que llegan por localidad (ITER, EIC en localidades de 50 000 y más, BIT por localidad) se
agregan al municipio con la clave INEGI de 5 dígitos que trae cada fila. Dos modos, según la unidad del
indicador (RT-15, R11):

- «suma»: conteos (personas, viviendas, unidades). Un valor vacío no es cero: la localidad sin dato no
  suma y, si un municipio no tiene ninguna localidad con dato, no aparece en el resultado (nunca se
  inventa un cero).
- «promedio_ponderado»: porcentajes y tasas, ponderados por su denominador (`peso`). Sin denominador no
  hay promedio: el municipio queda sin valor en lugar de promediar a ciegas.

El dominio no lee archivos ni conoce el catálogo territorial: quien agrega le pasa la clave de municipio
de cada localidad (el cruce localidad-municipio vive en el marco geoestadístico, E1).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

MODOS = ("suma", "promedio_ponderado")


@dataclass(frozen=True)
class ValorLocalidad:
    """Lo que la agregación necesita de una localidad ya leída."""

    municipio: str  # clave INEGI de municipio, 5 dígitos
    valor: Decimal | None
    peso: Decimal | None = None  # denominador del porcentaje o tasa; None en conteos


def sumar_conteos(valores: Iterable[ValorLocalidad]) -> dict[str, Decimal]:
    """Suma por municipio; los vacíos no suman y un municipio sin datos no aparece."""
    totales: dict[str, Decimal] = {}
    for valor in valores:
        if valor.valor is None:
            continue
        totales[valor.municipio] = totales.get(valor.municipio, Decimal(0)) + valor.valor
    return totales


def promedio_ponderado(valores: Iterable[ValorLocalidad]) -> dict[str, Decimal | None]:
    """Promedio por municipio ponderado por el denominador; None si no hay con qué ponderar."""
    numeradores: dict[str, Decimal] = {}
    denominadores: dict[str, Decimal] = {}
    municipios: set[str] = set()
    for valor in valores:
        municipios.add(valor.municipio)
        if valor.valor is None or valor.peso is None:
            continue
        numeradores[valor.municipio] = numeradores.get(valor.municipio, Decimal(0)) + valor.valor * valor.peso
        denominadores[valor.municipio] = denominadores.get(valor.municipio, Decimal(0)) + valor.peso
    return {
        municipio: (
            numeradores[municipio] / denominadores[municipio] if denominadores.get(municipio) else None
        )
        for municipio in sorted(municipios)
    }


def agregar(valores: Iterable[ValorLocalidad], *, modo: str) -> dict[str, Decimal | None]:
    """Agrega por municipio en el modo del indicador; el modo es el de su unidad, no una adivinanza."""
    if modo == "suma":
        return {clave: valor for clave, valor in sumar_conteos(valores).items()}
    if modo == "promedio_ponderado":
        return promedio_ponderado(valores)
    raise ValueError(f"El modo «{modo}» no es uno de {sorted(MODOS)}")
