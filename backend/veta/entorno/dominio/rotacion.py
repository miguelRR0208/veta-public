"""Rotación semanal de las búsquedas de demanda por municipio y tema (E11, decisión 16 del 12 nov; RF-M2-04).

Las búsquedas de actores no traen una nota como «vecinos de X sin agua» si no nombra a un actor. Por eso hay
búsquedas por municipio y tema, pero 58 municipios por 5 temas son 290 consultas: lanzarlas todas cada semana
a Google News sería mucho de golpe. Los municipios se reparten en `grupos` grupos fijos (por su clave, en
orden) y cada semana ISO toca uno: en `grupos` semanas se recorre todo el estado. Las búsquedas de actores y
de sitios no rotan.
"""

from collections.abc import Sequence
from datetime import date

MUNICIPIO_TEMA = "municipio_tema"


class RotacionInvalida(ValueError):
    pass


def grupo_de_la_semana(hasta: date, grupos: int) -> int:
    """El grupo que toca en la semana ISO de `hasta` (0 a grupos - 1)."""
    if grupos < 1:
        raise RotacionInvalida("La rotación necesita al menos un grupo")
    anio, semana, _ = hasta.isocalendar()
    return (anio * 53 + semana) % grupos


def grupo_del_municipio(cvegeo: str, municipios: Sequence[str], grupos: int) -> int:
    """Grupo fijo de un municipio: su lugar en la lista ordenada de municipios con búsquedas, módulo
    grupos."""
    if grupos < 1:
        raise RotacionInvalida("La rotación necesita al menos un grupo")
    orden = sorted(set(municipios))
    if cvegeo not in orden:
        raise RotacionInvalida(f"«{cvegeo}» no está entre los municipios de la rotación")
    return orden.index(cvegeo) % grupos


def toca(tipo: str, cvegeo: str | None, municipios: Sequence[str], hasta: date, grupos: int) -> bool:
    """Si una búsqueda corre en la corrida que termina en `hasta`. Solo rotan las de municipio y tema."""
    if tipo != MUNICIPIO_TEMA or not cvegeo:
        return True
    return grupo_del_municipio(cvegeo, municipios, grupos) == grupo_de_la_semana(hasta, grupos)
