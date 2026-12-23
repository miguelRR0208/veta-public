"""Caso de uso: calcular los cruces espaciales de un tipo de unidad (E7, Sesión 3, RT-14, IC-15,
ADR-015, RT-16).

Para cada unidad de una versión: PostGIS calcula la intersección de área con cada municipio y
las localidades que caen dentro por punto en polígono; las proporciones se validan (suman 1
dentro de tolerancia, o menos si la unidad se sale del estado); los cruces anteriores de esa
unidad se reemplazan por los nuevos, en una sola operación, y el linaje queda registrado con
las dos versiones (la de la unidad y la del Marco). Se recalcula cuando cambia cualquiera de
las dos versiones. Si la suma es imposible, se detiene sin escribir nada.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from veta.territorial.dominio.cruce_espacial import (
    TIPOS_UNIDAD,
    metodo_para,
    proporcion,
    validar_suma,
)


@dataclass(frozen=True)
class UnidadCruce:
    """Una unidad espacial de una versión, con su área total (EPSG:6372, en m²)."""

    id: int
    tipo: str
    clave_origen: str
    version_id: int


@dataclass(frozen=True)
class CruceCalculado:
    """Un cruce ya calculado: proporción del área de la unidad en ese territorio."""

    territorio_id: int
    proporcion: Decimal | None  # None en punto en polígono: no hay área que repartir
    metodo: str


@dataclass(frozen=True)
class ResultadoCruces:
    unidades: int
    cruces: int
    parciales: tuple[str, ...]  # claves de origen de las unidades que se salen del estado


class CrucesImposibles(Exception):
    """Los cruces no se pueden calcular (versión que no es Marco, suma imposible, tipo malo)."""


class RepositorioCruces(Protocol):
    def unidades(self, tipo: str, version_id: int) -> list[UnidadCruce]: ...
    def ultimas_versiones_unidad(self) -> dict[str, int]: ...
    def es_marco(self, version_id: int) -> bool: ...
    def intersecciones(self, unidad_id: int) -> list[tuple[int, Decimal, Decimal]]: ...
    def localidades_dentro(self, unidad_id: int) -> list[int]: ...
    def reemplazar_cruces(self, unidad_id: int, cruces: list[CruceCalculado]) -> int: ...


def _cruces_de_unidad(unidad: UnidadCruce, repo: RepositorioCruces) -> tuple[list[CruceCalculado], bool]:
    try:
        proporciones = {
            municipio_id: proporcion(area, total)
            for municipio_id, area, total in repo.intersecciones(unidad.id)
        }
        cubre = validar_suma(proporciones)
    except ValueError as error:
        raise CrucesImposibles(
            f"los cruces de {unidad.clave_origen} no se pueden calcular: {error}"
        ) from error
    cruces = [
        CruceCalculado(
            territorio_id=municipio_id,
            proporcion=valor,
            metodo=metodo_para(unidad.tipo, territorio_es_punto=False),
        )
        for municipio_id, valor in sorted(proporciones.items())
    ]
    cruces.extend(
        CruceCalculado(
            territorio_id=localidad_id,
            proporcion=None,
            metodo=metodo_para(unidad.tipo, territorio_es_punto=True),
        )
        for localidad_id in sorted(repo.localidades_dentro(unidad.id))
    )
    return cruces, cubre


def calcular_cruces(
    tipo: str,
    version_unidad_id: int,
    version_marco_id: int,
    *,
    repo: RepositorioCruces,
    registrar_linaje,
) -> ResultadoCruces | None:
    """Calcula y guarda los cruces de un tipo de unidad en una versión del Marco."""
    if tipo not in TIPOS_UNIDAD:
        raise CrucesImposibles(f"tipo de unidad desconocido: «{tipo}»")
    if not repo.es_marco(version_marco_id):
        raise CrucesImposibles(f"la versión {version_marco_id} no es del Marco Geoestadístico")
    unidades = repo.unidades(tipo, version_unidad_id)
    if not unidades:
        return None
    parciales: list[str] = []
    total = 0
    for unidad in unidades:
        cruces, cubre = _cruces_de_unidad(unidad, repo)
        if not cubre:
            parciales.append(unidad.clave_origen)
        total += repo.reemplazar_cruces(unidad.id, cruces)
        registrar_linaje("oro.unidad_espacial", unidad.id, [version_unidad_id, version_marco_id])
    return ResultadoCruces(unidades=len(unidades), cruces=total, parciales=tuple(parciales))


def calcular_cruces_marco(
    version_marco_id: int,
    *,
    repo: RepositorioCruces,
    registrar_linaje,
) -> ResultadoCruces | None:
    """Recalcula los cruces de todos los tipos de unidad con la última versión de cada uno."""
    if not repo.es_marco(version_marco_id):
        return None
    unidades = 0
    cruces = 0
    parciales: list[str] = []
    for tipo, version_unidad_id in sorted(repo.ultimas_versiones_unidad().items()):
        resultado = calcular_cruces(
            tipo, version_unidad_id, version_marco_id, repo=repo, registrar_linaje=registrar_linaje
        )
        if resultado is None:
            continue
        unidades += resultado.unidades
        cruces += resultado.cruces
        parciales.extend(resultado.parciales)
    if unidades == 0:
        return None
    return ResultadoCruces(unidades=unidades, cruces=cruces, parciales=tuple(parciales))
