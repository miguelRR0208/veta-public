"""Caso de uso: consolidar las localidades en oro desde la plata del ITER 2020 (IC-15).

Escucha `plata.conjunto_validado` (como el del territorio). Solo actúa con versiones del ITER. Toda
localidad cuelga de su municipio: si alguno no está en el catálogo (el Marco aún no se consolida), no se
escribe ninguna y el error deja que el despachador reintente (ADR-038). Idempotente por clave.
"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import LectorConfigurado, LectorLocalidadesPlata, LocalidadLeida
from veta.plataforma.aplicacion import operacion as servicios

Transaccion = Callable[[], AbstractContextManager[Any]]


class MunicipioInexistente(LookupError):
    """Alguna localidad apunta a un municipio que aún no está en el catálogo territorial."""


class RepositorioLocalidades(Protocol):
    def municipios_existentes(self, claves: set[str]) -> set[str]: ...

    def guardar_localidades(self, localidades: Sequence[LocalidadLeida], version_id: int) -> int: ...


class Operacion:
    """Eventos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)


def consolidar_localidades(
    version_id: int,
    *,
    repo: RepositorioLocalidades,
    lector: LectorLocalidadesPlata | None = None,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> int | None:
    lector = lector or LectorConfigurado()
    operacion = operacion or Operacion()
    if not lector.es_iter2020(version_id):
        return None
    localidades = lector.localidades_del_iter(version_id)
    requeridos = {loc.cvegeo_mun for loc in localidades}
    faltantes = sorted(requeridos - repo.municipios_existentes(requeridos))
    if faltantes:
        raise MunicipioInexistente(
            f"Faltan {len(faltantes)} municipios en el catálogo (¿ya se consolidó el Marco?): "
            + ", ".join(faltantes[:10])
        )
    with transaccion():
        total = repo.guardar_localidades(localidades, version_id)
        operacion.publicar(
            EventoDominio(
                "oro.territorio_actualizado",
                {"version_id": version_id, "localidades": total},
                f"territorio:{version_id}",
            )
        )
    return total
