"""Partidos de la campaña y coaliciones vigentes en siglas de la boleta (E4, decisiones B y C).

- Los partidos de la campaña son los de `oro.partido` ligados a su `partido_actor`; si ese actor es una
  coalición, también los ligados a los actores que la integran (vínculo `integra`, vigente).
- Las coaliciones del catálogo vigente se pasan en siglas a la segmentación y a los escenarios: allí se les
  quitan los partidos propios y lo que queda forma un bloque rival. Un partido o independiente que no está en
  ninguna cuenta solo.
- La alianza de hoy se aplica a las elecciones pasadas: es un supuesto y se muestra.
- Solo cuentan los votos de partidos e independientes; nulos y no registrados no son de nadie, pero sí
  están en la votación total.
"""

from collections.abc import Iterable, Mapping, Set
from fractions import Fraction

INDEPENDIENTE = "CAND_IND_"


def siglas(actores: Iterable[int], partidos_por_actor: Mapping[int, frozenset[str]]) -> frozenset[str]:
    return frozenset(p for a in actores for p in partidos_por_actor.get(a, frozenset()))


def ligas_por_clave(sin_liga: Iterable[str], actores_partido: Mapping[str, int]) -> dict[str, int]:
    """Cada partido sin actor, con el actor partido de la misma clave (sigla → actor; 7 dic 2026).

    Solo se proponen ligas para partidos sin actor: lo ligado a mano en el panel no se toca. La coincidencia
    es exacta; los partidos que no coinciden se ligan en el panel.
    """
    return {clave: actores_partido[clave] for clave in sorted(sin_liga) if clave in actores_partido}


def partidos_de_campana(
    partido_actor_id: int | None,
    coaliciones: Mapping[int, frozenset[int]],
    partidos_por_actor: Mapping[int, frozenset[str]],
) -> frozenset[str]:
    if partido_actor_id is None:
        return frozenset()
    actores = {partido_actor_id} | coaliciones.get(partido_actor_id, frozenset())
    return siglas(actores, partidos_por_actor)


def coaliciones_en_siglas(
    coaliciones: Mapping[int, frozenset[int]], partidos_por_actor: Mapping[int, frozenset[str]]
) -> tuple[frozenset[str], ...]:
    """Cada coalición con al menos un partido ligado, sin repetir y en orden estable."""
    todas = {siglas(integrantes, partidos_por_actor) for integrantes in coaliciones.values()}
    return tuple(sorted((c for c in todas if c), key=lambda c: sorted(c)))


def contendientes(votos: Mapping[str, Fraction], partidos: Set[str]) -> dict[str, Fraction]:
    """Votos de partidos (ya repartidos) e independientes: sin nulos ni no registrados."""
    return {k: v for k, v in votos.items() if k in partidos or k.startswith(INDEPENDIENTE)}
