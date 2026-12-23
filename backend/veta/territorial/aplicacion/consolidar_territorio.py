"""Caso de uso: consolidar el catálogo territorial en oro desde la plata del Marco Geoestadístico (IC-15).

Escucha `plata.conjunto_validado`. Solo actúa con versiones del Marco y solo si la carga quedó completa:
el catálogo es la columna vertebral de todo dato territorial y no se arma con un universo a medias
(RT-03). Idempotente: crea o actualiza por clave. Al terminar publica `oro.territorio_actualizado`.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import LectorConfigurado, LectorTerritorioPlata
from veta.plataforma.aplicacion import operacion as servicios
from veta.territorial.puertos.territorio import RepositorioTerritorio

Transaccion = Callable[[], AbstractContextManager[Any]]
EVENTO_TERRITORIO_ACTUALIZADO = "oro.territorio_actualizado"


class Operacion:
    """Eventos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)


@dataclass(frozen=True)
class ResultadoConsolidacion:
    entidades: int
    municipios: int


def consolidar_territorio(
    version_id: int,
    *,
    repo: RepositorioTerritorio,
    lector: LectorTerritorioPlata | None = None,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> ResultadoConsolidacion | None:
    lector = lector or LectorConfigurado()
    operacion = operacion or Operacion()
    if not lector.es_marco_geoestadistico(version_id):
        return None
    entidades, municipios = lector.territorio_del_marco(version_id)
    with transaccion():
        for entidad in entidades:
            repo.guardar_entidad(entidad.cvegeo, entidad.nombre, entidad.geom_wkb, version_id)
        for municipio in municipios:
            repo.guardar_municipio(
                municipio.cvegeo,
                municipio.cve_ent,
                municipio.cve_mun,
                municipio.nombre,
                municipio.geom_wkb,
                version_id,
            )
        resultado = ResultadoConsolidacion(len(entidades), len(municipios))
        operacion.publicar(
            EventoDominio(
                EVENTO_TERRITORIO_ACTUALIZADO,
                {
                    "version_id": version_id,
                    "entidades": resultado.entidades,
                    "municipios": resultado.municipios,
                },
                f"territorio:{version_id}",
            )
        )
    return resultado
