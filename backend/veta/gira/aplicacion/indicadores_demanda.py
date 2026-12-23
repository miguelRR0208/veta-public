"""Caso de uso: qué indicador oficial se cruza con cada tema de la demanda, por campaña (UI-02 y UI-14; E11).

`configurar_demanda <campana>` siembra la tabla por omisión (`catalogos/indicador_demanda_por_omision.csv`)
solo si la campaña aún no tiene ninguno; después se edita en el panel («Indicadores de la demanda»). Antes de
guardar se comprueba que el tema exista en el catálogo del discurso y que el indicador exista y tenga sentido
(más es peor o más es mejor): un indicador neutro no tiene lado adverso. Cada alta o baja queda en la
bitácora.
"""

from collections.abc import Iterable
from typing import Protocol

from veta.gira.dominio.demanda import SENTIDOS, DemandaInvalida
from veta.plataforma.aplicacion import operacion

__all__ = ["DemandaInvalida", "sembrar", "validar"]

TABLA = "campana.indicador_demanda"


class RepositorioIndicadoresDemanda(Protocol):
    def temas(self) -> set[str]:
        """Claves de los temas vigentes del discurso."""
        ...

    def sentidos(self) -> dict[str, str]:
        """Clave de cada indicador con su sentido."""
        ...

    def pares(self, campana_id: int) -> set[tuple[str, str]]: ...

    def crear(self, campana_id: int, pares: Iterable[tuple[str, str]], usuario_id: int | None) -> int: ...


def validar(tema: str, indicador: str, repo: RepositorioIndicadoresDemanda) -> None:
    if tema not in repo.temas():
        raise DemandaInvalida(f"«{tema}» no es un tema vigente del discurso")
    sentido = repo.sentidos().get(indicador)
    if sentido is None:
        raise DemandaInvalida(f"«{indicador}» no es un indicador del catálogo")
    if sentido not in SENTIDOS:
        raise DemandaInvalida(f"«{indicador}» es neutro: no tiene un lado adverso para cruzarlo")


def sembrar(
    campana_id: int,
    pares: Iterable[tuple[str, str]],
    repo: RepositorioIndicadoresDemanda,
    *,
    usuario_id: int | None = None,
) -> tuple[int, list[str]]:
    """Crea los pares por omisión si la campaña no tiene ninguno. Devuelve (creados, avisos de lo omitido)."""
    if repo.pares(campana_id):
        return 0, ["La campaña ya tiene indicadores de la demanda: no se siembra nada"]
    validos: list[tuple[str, str]] = []
    avisos: list[str] = []
    for tema, indicador in pares:
        try:
            validar(tema, indicador, repo)
        except DemandaInvalida as e:
            avisos.append(f"Se omite {tema}–{indicador}: {e}")
        else:
            validos.append((tema, indicador))
    creados = repo.crear(campana_id, validos, usuario_id) if validos else 0
    if creados:
        operacion.registrar_en_bitacora(
            "alta",
            objeto_tipo=TABLA,
            campana_id=campana_id,
            usuario_id=usuario_id,
            detalle={"paso": "indicadores_demanda_sembrados", "pares": [f"{t}:{i}" for t, i in validos]},
        )
    return creados, avisos
