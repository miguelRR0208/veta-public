"""Casos de uso de la configuración de cálculo por campaña (RF-G-05, UI-02, ADR-024).

- `vigentes`: la versión en uso; si la campaña nunca se configuró, los valores por defecto (sin id).
- `cambiar_parametros`: valida, crea una versión nueva, la anota en la bitácora y publica
  `campana.configuracion_cambiada`. Sin diferencias no hace nada (no hay recálculo de más).
- `nueva_version`: copia la versión vigente con otro motivo. La usan los módulos dueños de las otras tablas
  de configuración (elecciones de referencia, indicadores de necesidad) para que toda la configuración
  tenga una sola versión (decisión L, 4 nov, E4).

Todo se escribe en la transacción y el contexto de seguridad de quien llama. Los demás módulos usan este
punto con tipos simples; `PlataformaConfig.ready()` conecta el repositorio del ORM.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.plataforma.dominio.configuracion import Parametros, ParametrosInvalidos, desde_valores
from veta.plataforma.puertos.configuracion import CampanaParaCalculo, RepositorioParametros

from . import operacion

__all__ = [
    "EVENTO_CONFIGURACION",
    "CampanaParaCalculo",
    "Parametros",
    "ParametrosInvalidos",
    "VersionConfiguracion",
    "cambiar_parametros",
    "campana",
    "configurar",
    "nueva_version",
    "repositorio",
    "vigentes",
]

EVENTO_CONFIGURACION = "campana.configuracion_cambiada"

_repo: RepositorioParametros | None = None


def configurar(repo: RepositorioParametros | None) -> None:
    global _repo
    _repo = repo


def repositorio() -> RepositorioParametros | None:
    """El repositorio conectado (las pruebas lo guardan para restaurarlo)."""
    return _repo


def _actual(repo: RepositorioParametros | None) -> RepositorioParametros:
    elegido = repo if repo is not None else _repo
    if elegido is None:
        raise RuntimeError("Repositorio de parámetros sin configurar: PlataformaConfig.ready() lo conecta")
    return elegido


@dataclass(frozen=True)
class VersionConfiguracion:
    id: int | None  # None = nunca configurada: valores por defecto de ADR-024
    parametros: Parametros


def campana(campana_id: int, *, repo: RepositorioParametros | None = None) -> CampanaParaCalculo | None:
    return _actual(repo).campana(campana_id)


def vigentes(campana_id: int, *, repo: RepositorioParametros | None = None) -> VersionConfiguracion:
    guardada = _actual(repo).vigentes(campana_id)
    if guardada is None:
        return VersionConfiguracion(None, Parametros())
    return VersionConfiguracion(*guardada)


def cambiar_parametros(
    campana_id: int,
    cambios: Mapping[str, Any],
    *,
    usuario_id: int | None,
    repo: RepositorioParametros | None = None,
) -> int | None:
    """Devuelve el id de la versión nueva, o None si los valores no cambian."""
    actual = vigentes(campana_id, repo=repo)
    nuevos = desde_valores(actual.parametros, cambios)
    diferencias = actual.parametros.diferencias(nuevos)
    if not diferencias and actual.id is not None:
        return None
    return _guardar(campana_id, nuevos, usuario_id, "parametros", {"cambios": diferencias}, repo)


def nueva_version(
    campana_id: int,
    *,
    motivo: str,
    usuario_id: int | None,
    detalle: Mapping[str, Any] | None = None,
    repo: RepositorioParametros | None = None,
) -> int:
    """Versión nueva con los mismos parámetros, porque cambió otra parte de la configuración."""
    actual = vigentes(campana_id, repo=repo)
    return _guardar(campana_id, actual.parametros, usuario_id, motivo, dict(detalle or {}), repo)


def _guardar(
    campana_id: int,
    parametros: Parametros,
    usuario_id: int | None,
    motivo: str,
    detalle: dict[str, Any],
    repo: RepositorioParametros | None,
) -> int:
    nuevo_id = _actual(repo).guardar(campana_id, parametros, usuario_id)
    operacion.registrar_en_bitacora(
        "cambio",
        objeto_tipo="campana.parametros",
        objeto_id=nuevo_id,
        campana_id=campana_id,
        usuario_id=usuario_id,
        detalle={"motivo": motivo, **detalle},
    )
    operacion.publicar(
        EventoDominio(
            EVENTO_CONFIGURACION,
            {"campana_id": campana_id, "parametros_id": nuevo_id, "motivo": motivo},
            f"configuracion:{campana_id}:{nuevo_id}",
        )
    )
    return nuevo_id
