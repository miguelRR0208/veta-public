"""Criterios de «lo que destaca» (RF-M1-04, ADR-024; E5, decisión del 5 nov). Puro, sin Django.

Un solo criterio para la ficha del municipio (`territorial`, `lectura.destacado`) y para el motor de hallazgos
(`hallazgos`, reglas `extremo_estatal`, `cambio_fuerte` y `cifra_titular`). Es un núcleo compartido: funciones
puras, sin entidades ni puertos, en la capa que los dos módulos pueden usar sin conocerse.

- **Confianza de un dato:** con CV de 30 % o más, o la marca `precision_baja`, el valor no destaca ni entra a
  ninguna regla; con CV de 15 % o más, o una marca de cuidado, la confianza baja a media (decisión AG).
- **Extremos:** los primeros y los últimos `n` lugares del estado, con empates; si un lugar cae en los dos
  lados, gana «primeros».
- **Cambio fuerte:** el umbral es el percentil (rango más cercano) de los cambios absolutos; hacen falta al
  menos dos municipios con cambio y un umbral mayor que 0.
"""

import math
from collections.abc import Callable, Iterable, Sequence
from decimal import Decimal

from veta.compartido.calidad import UMBRAL_CV_PRECISION_BAJA

CV_MEDIA = Decimal("15")
CV_EXCLUYE = UMBRAL_CV_PRECISION_BAJA
MARCAS_EXCLUYEN = frozenset({"precision_baja"})
MARCAS_MEDIA = frozenset(
    {"cuestionado", "dato_viejo", "ruptura_metodologica", "suma_fuera_tolerancia", "estimado", "incompleto"}
)


def confianza_dato(cv: Decimal | None, marcas: Iterable[str]) -> str | None:
    """`alta`, `media` o None (precisión baja: no destaca ni entra a ninguna regla)."""
    propias = set(marcas)
    if MARCAS_EXCLUYEN & propias or (cv is not None and cv >= CV_EXCLUYE):
        return None
    if MARCAS_MEDIA & propias or (cv is not None and cv >= CV_MEDIA):
        return "media"
    return "alta"


def marcas_de_cuidado(marcas: Iterable[str]) -> tuple[str, ...]:
    """Las marcas que viajan hasta el hallazgo o el destacado (por ejemplo, `estimado`)."""
    return tuple(sorted(set(marcas) & MARCAS_MEDIA))


def lados_extremos[T](
    elementos: Sequence[T], lugar: Callable[[T], int], *, total: int, n: int
) -> tuple[list[T], list[T]]:
    primeros = [e for e in elementos if lugar(e) <= n]
    ultimos = [e for e in elementos if lugar(e) > total - n and e not in primeros]
    return primeros, ultimos


def umbral_cambio(cambios: Iterable[Decimal], percentil: Decimal) -> Decimal | None:
    absolutos = sorted(abs(c) for c in cambios)
    if len(absolutos) < 2:
        return None
    rango = math.ceil(Decimal(len(absolutos)) * percentil / 100)
    umbral = absolutos[max(rango, 1) - 1]
    return None if umbral == 0 else umbral
