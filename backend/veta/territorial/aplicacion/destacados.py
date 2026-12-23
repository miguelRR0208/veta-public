"""Caso de uso: «lo que destaca» de la campaña (`lectura.destacado`; RF-M1-04; E5, decisión AF).

Se rehace entero con los parámetros vigentes de la campaña (`lugares_extremos`, `percentil_cambio`) sobre
todos los indicadores municipales de su entidad. Va aparte del recálculo de segmentos y prioridad: no
necesita candidato, partidos ni alianzas, así que una campaña recién creada ya ve lo que destaca. Es barato
(un valor por municipio e indicador), por eso no lleva clave de idempotencia. Corre en el contexto de
seguridad de la campaña.
"""

from collections.abc import Sequence
from typing import Protocol

from veta.plataforma.aplicacion import configuracion
from veta.territorial.dominio.destacados import Destacado, ValorParaDestacar, destacados


class RepositorioDestacados(Protocol):
    def valores_para_destacar(self, cve_ent: str) -> list[ValorParaDestacar]:
        """Valores municipales del periodo más reciente de cada indicador, con su lugar en el estado."""
        ...

    def reemplazar_destacados(self, campana_id: int, filas: Sequence[Destacado]) -> None: ...


def recalcular_destacados(campana_id: int, *, repo: RepositorioDestacados) -> int | None:
    campana = configuracion.campana(campana_id)
    if campana is None:
        return None
    p = configuracion.vigentes(campana_id).parametros
    filas = destacados(
        repo.valores_para_destacar(campana.cve_ent), lugares=p.lugares_extremos, percentil=p.percentil_cambio
    )
    repo.reemplazar_destacados(campana_id, filas)
    return len(filas)
