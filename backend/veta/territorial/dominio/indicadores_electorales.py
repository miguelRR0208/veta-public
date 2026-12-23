"""Indicadores del ámbito «Electoral y político» calculados con los resultados (C-25, 13 nov 2026).

Decisión del usuario: participación de ayuntamiento 2024 y de gubernatura 2021, y la lista nominal de
2024, por municipio (y el estado), para la ficha, los cruces y los hallazgos. Salen de
`lectura.resultado_territorio`, con la misma regla de Resultados (votos entre lista nominal, sin especiales
ni anuladas). El detalle por sección y por partido se queda en la capa Resultados.
"""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class IndicadorElectoral:
    clave: str  # clave completa del catálogo
    cargo: str
    anio: int
    medida: str  # «participacion» (porcentaje) o «lista_nominal» (personas)


INDICADORES = (
    IndicadorElectoral("I-134.PART_AYUN_2024", "ayuntamiento", 2024, "participacion"),
    IndicadorElectoral("I-134.PART_GUB_2021", "gubernatura", 2021, "participacion"),
    IndicadorElectoral("I-133.LISTA_AYUN_2024", "ayuntamiento", 2024, "lista_nominal"),
)


def valor(medida: str, participacion: Decimal | None, lista_nominal: int | None) -> Decimal | None:
    """Participación en porcentaje (0 a 100) o la lista nominal; None si el resultado no la trae."""
    if medida == "participacion":
        return None if participacion is None else (participacion * 100).quantize(Decimal("0.000001"))
    if medida == "lista_nominal":
        return None if not lista_nominal else Decimal(lista_nominal)
    raise ValueError(f"Medida desconocida: {medida}")
