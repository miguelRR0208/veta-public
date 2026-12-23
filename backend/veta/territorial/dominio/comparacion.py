"""Comparaciones de una cifra dentro del estado (RF-M1-03), siempre dentro de la misma metodología.

El lugar estatal ordena los municipios según el `sentido` del indicador; 1 es el mejor lugar. En los
indicadores neutros el orden solo dice quién tiene más, no quién está mejor. La vista
`lectura.indicador_territorio` aplica la misma regla en SQL (una prueba de integración las compara).
"""

from collections.abc import Hashable, Mapping
from decimal import Decimal

SENTIDOS = {"mas_es_mejor", "mas_es_peor", "neutro"}


def lugar_estatal[Clave: Hashable](
    valores: Mapping[Clave, Decimal | None], sentido: str
) -> dict[Clave, int | None]:
    """Lugar de cada valor como RANK de SQL: los empates comparten lugar y el siguiente salta."""
    if sentido not in SENTIDOS:
        raise ValueError(f"El sentido «{sentido}» no es uno de {sorted(SENTIDOS)}")
    con_valor = {clave: valor for clave, valor in valores.items() if valor is not None}
    descendente = sentido != "mas_es_peor"
    lugares: dict[Clave, int | None] = {clave: None for clave in valores}
    for clave, valor in con_valor.items():
        mejores = sum(1 for otro in con_valor.values() if (otro > valor if descendente else otro < valor))
        lugares[clave] = mejores + 1
    return lugares


def diferencia(valor: Decimal | None, estatal: Decimal | None) -> Decimal | None:
    if valor is None or estatal is None:
        return None
    return valor - estatal
