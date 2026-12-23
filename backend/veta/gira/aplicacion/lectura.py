"""Lectura de eventos y visitas para los demás módulos y la API (patrón de ADR-039).

`GiraConfig.ready()` conecta la implementación del ORM. Los demás módulos usan estas funciones, nunca las
tablas de `gira`.
"""

import re
from collections.abc import Collection
from datetime import date

from veta.gira.puertos.lectura import EventoLeido, LectorGira, Ubicacion, VisitasActor, VisitasMunicipio

__all__ = [
    "ClaveNoValida",
    "EventoLeido",
    "NoEncontrado",
    "Ubicacion",
    "VisitasActor",
    "VisitasMunicipio",
    "configurar",
    "leer_evento",
    "ubicar_evidencia",
    "visitas_del_actor",
    "visitas_del_municipio",
]

_CVEGEO = re.compile(r"\d{5}")
_ACTOR = re.compile(r"[a-z][a-z0-9_]{0,59}")


class NoEncontrado(LookupError):
    pass


class ClaveNoValida(ValueError):
    pass


_lector: LectorGira | None = None


def configurar(lector: LectorGira | None) -> None:
    global _lector
    _lector = lector


def _actual(lector: LectorGira | None) -> LectorGira:
    if lector is not None:
        return lector
    if _lector is None:
        raise RuntimeError("Lectura de gira sin configurar: GiraConfig.ready() debe llamar a configurar()")
    return _lector


def ubicar_evidencia(ids: Collection[str], *, lector: LectorGira | None = None) -> dict[str, list[Ubicacion]]:
    """Cada id con el evento vigente donde existe. Lo que no existe no aparece."""
    salida: dict[str, list[Ubicacion]] = {}
    if ids:
        for u in _actual(lector).ubicar(ids):
            salida.setdefault(u.clave, []).append(u)
    return salida


def leer_evento(evento_id: str, *, lector: LectorGira | None = None) -> EventoLeido:
    evento = _actual(lector).evento(evento_id)
    if evento is None:
        raise NoEncontrado(f"No existe el evento «{evento_id}»")
    return evento


def visitas_del_municipio(cvegeo: str, *, lector: LectorGira | None = None) -> VisitasMunicipio:
    if not _CVEGEO.fullmatch(cvegeo):
        raise ClaveNoValida(f"«{cvegeo}» no es una clave de municipio de cinco dígitos")
    return _actual(lector).visitas_municipio(cvegeo)


def visitas_del_actor(
    actor: str, desde: date | None = None, hasta: date | None = None, *, lector: LectorGira | None = None
) -> VisitasActor:
    """Visitas públicas de un actor (E9, giras de los rivales): solo lectura, sin tablas nuevas."""
    if not _ACTOR.fullmatch(actor):
        raise ClaveNoValida(f"«{actor}» no es una clave de actor")
    if desde and hasta and desde > hasta:
        raise ClaveNoValida("El periodo termina antes de empezar")
    return _actual(lector).visitas_actor(actor, desde, hasta)
