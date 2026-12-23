"""Casos de uso de la configuración electoral por campaña (RF-G-05, UI-02; ADR-024, ADR-027).

Cambiar las elecciones de referencia o los indicadores de necesidad crea una versión nueva de la
configuración en plataforma (`nueva_version`), que anota la bitácora y publica
`campana.configuracion_cambiada`: así toda la configuración tiene una sola versión, que es la clave de
idempotencia de los recálculos (decisión L, 4 nov). Sin cambios no se hace nada.

`aplicar_por_omision` llena lo que falte con `catalogos/configuracion_por_omision.csv` (decisiones A y K): si
una elección o un indicador de la lista no está cargado, lo dice en vez de fallar, y no toca lo que la campaña
ya configuró.

Quien llama abre la transacción y el contexto de seguridad de la campaña.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from veta.plataforma.aplicacion import configuracion
from veta.territorial.dominio.configuracion_electoral import (
    ConfiguracionInvalida,
    FilaOmision,
    separar_cargo_anio,
    validar_necesidad,
    validar_referencias,
)
from veta.territorial.puertos.configuracion import RepositorioConfiguracionElectoral

__all__ = [
    "ConfiguracionInvalida",
    "ResultadoOmision",
    "aplicar_por_omision",
    "guardar_indicadores_necesidad",
    "guardar_referencias",
]


def _texto(pesos: Mapping[int, Decimal]) -> dict[str, str]:
    return {str(k): str(v) for k, v in sorted(pesos.items())}


def guardar_referencias(
    campana_id: int,
    pesos: Mapping[int, Decimal],
    *,
    usuario_id: int | None,
    repo: RepositorioConfiguracionElectoral,
) -> int | None:
    """Devuelve la versión nueva de la configuración, o None si no hay cambios."""
    validar_referencias(pesos)
    existentes = repo.elecciones(list(pesos))
    faltan = sorted(set(pesos) - set(existentes))
    if faltan:
        raise ConfiguracionInvalida(f"Elecciones que no existen: {faltan}")
    antes = repo.referencias(campana_id)
    if antes == dict(pesos):
        return None
    repo.reemplazar_referencias(campana_id, pesos, usuario_id)
    return configuracion.nueva_version(
        campana_id,
        motivo="elecciones_referencia",
        usuario_id=usuario_id,
        detalle={"antes": _texto(antes), "despues": _texto(pesos)},
    )


def guardar_indicadores_necesidad(
    campana_id: int,
    ids: Sequence[int],
    *,
    usuario_id: int | None,
    repo: RepositorioConfiguracionElectoral,
) -> int | None:
    unicos = sorted(set(ids))
    sentidos = repo.sentidos(unicos)
    faltan = sorted(set(unicos) - set(sentidos))
    if faltan:
        raise ConfiguracionInvalida(f"Indicadores que no existen: {faltan}")
    validar_necesidad(sentidos)
    antes = sorted(repo.indicadores_necesidad(campana_id))
    if antes == unicos:
        return None
    repo.reemplazar_indicadores_necesidad(campana_id, unicos, usuario_id)
    return configuracion.nueva_version(
        campana_id,
        motivo="indicadores_necesidad",
        usuario_id=usuario_id,
        detalle={"antes": antes, "despues": unicos},
    )


@dataclass(frozen=True)
class ResultadoOmision:
    version: int | None
    referencias: dict[int, Decimal] = field(default_factory=dict)
    indicadores: list[int] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def aplicar_por_omision(
    campana_id: int,
    cve_ent: str,
    filas: Sequence[FilaOmision],
    *,
    usuario_id: int | None,
    repo: RepositorioConfiguracionElectoral,
) -> ResultadoOmision:
    avisos: list[str] = []
    referencias: dict[int, Decimal] = {}
    indicadores: list[int] = []
    tiene_referencias = bool(repo.referencias(campana_id))
    tiene_necesidad = bool(repo.indicadores_necesidad(campana_id))

    if not tiene_referencias:
        for fila in (f for f in filas if f.tipo == "referencia"):
            cargo, anio = separar_cargo_anio(fila.clave)
            eleccion = repo.eleccion_por_cargo_y_anio(cve_ent, cargo, anio)
            if eleccion is None:
                avisos.append(f"La elección {fila.clave} no está cargada: no se usa como referencia")
            elif fila.peso is not None:
                referencias[eleccion] = fila.peso
        if referencias:
            try:
                validar_referencias(referencias)
            except ConfiguracionInvalida as error:
                avisos.append(f"Elecciones de referencia sin configurar: {error}")
                referencias = {}
        if referencias:
            repo.reemplazar_referencias(campana_id, referencias, usuario_id)
    else:
        avisos.append("La campaña ya tiene elecciones de referencia: no se cambian")

    if not tiene_necesidad:
        for fila in (f for f in filas if f.tipo == "necesidad"):
            indicador = repo.indicador_por_clave(fila.clave)
            if indicador is None:
                avisos.append(f"El indicador {fila.clave} no está en el catálogo")
            else:
                indicadores.append(indicador)
        if indicadores:
            try:
                validar_necesidad(repo.sentidos(indicadores))
            except ConfiguracionInvalida as error:
                avisos.append(f"Indicadores de necesidad sin configurar: {error}")
                indicadores = []
        if indicadores:
            repo.reemplazar_indicadores_necesidad(campana_id, indicadores, usuario_id)
    else:
        avisos.append("La campaña ya tiene indicadores de necesidad: no se cambian")

    version = None
    if referencias or indicadores:
        version = configuracion.nueva_version(
            campana_id,
            motivo="por_omision",
            usuario_id=usuario_id,
            detalle={"referencias": _texto(referencias), "indicadores": sorted(indicadores)},
        )
    return ResultadoOmision(version, referencias, sorted(indicadores), avisos)
