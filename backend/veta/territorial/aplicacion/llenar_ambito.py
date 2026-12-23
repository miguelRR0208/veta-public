"""Caso de uso: llenar el ámbito urbano/rural de las localidades (E7, Sesión 2).

Escucha `plata.conjunto_validado`; solo actúa con versiones del Marco Geoestadístico que traen la
capa `00l` en `plata.dato_tabular`. Escribe `oro.localidad.ambito` (dominio cerrado
`urbana`/`rural`) para las localidades que trae la capa; las que no trae se quedan como están, sin
inventarles ámbito.

Se detiene sin escribir nada si:
- la versión no es del Marco, o no trae filas de la capa `00l` (una versión procesada antes de E7:
  se llena al reprocesar el Marco);
- una fila trae un ámbito que no es `urbana` ni `rural`.
Idempotente: escribir el mismo ámbito dos veces deja la misma fila.
"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from typing import Any, Protocol

from veta.ingesta.aplicacion.consultas import LectorConfigurado


class LectorAmbito(Protocol):
    """Lo que el llenado necesita de plata: saber si la versión es del Marco y sus filas 00l."""

    def es_marco_geoestadistico(self, version_id: int) -> bool: ...
    def ambitos_00l(self, version_id: int) -> list[tuple[str, str]]: ...


Transaccion = Callable[[], AbstractContextManager[Any]]

AMBITOS_VALIDOS = ("urbana", "rural")


class LlenadoImposible(ValueError):
    pass


class RepositorioAmbito(Protocol):
    def guardar_ambitos(self, ambitos: Sequence[tuple[str, str]]) -> tuple[int, list[str]]:
        """Escribe el ámbito de cada localidad (clave de 9 dígitos, `urbana`/`rural`).

        Devuelve (actualizadas, no encontradas): una clave de la capa `00l` que no está en el
        catálogo de localidades no se inventa; se devuelve para que el caso de uso se detenga.
        """
        ...


def llenar_ambito(
    version_id: int,
    *,
    repo: RepositorioAmbito,
    lector: LectorAmbito | None = None,
    transaccion: Transaccion = nullcontext,
) -> int | None:
    lector = lector or LectorConfigurado()
    if not lector.es_marco_geoestadistico(version_id):
        return None
    ambitos = lector.ambitos_00l(version_id)
    if not ambitos:
        return None
    invalidos = sorted({a for _, a in ambitos if a not in AMBITOS_VALIDOS})
    if invalidos:
        raise LlenadoImposible(f"La capa 00l trae ámbitos que no son urbana ni rural: {', '.join(invalidos)}")
    with transaccion():
        actualizadas, no_encontradas = repo.guardar_ambitos(ambitos)
    if no_encontradas:
        muestra = ", ".join(sorted(no_encontradas)[:10])
        raise LlenadoImposible(
            f"La capa 00l trae {len(no_encontradas)} localidades que no están en el catálogo: {muestra}"
            + ("…" if len(no_encontradas) > 10 else "")
        )
    return actualizadas
