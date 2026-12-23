"""Caso de uso: escribir en oro los indicadores electorales (C-25) desde los resultados por territorio.

Corre después de `actualizar_resultados` (al llegar cómputos nuevos) y con el comando
`derivar_indicadores_electorales`. Cada valor queda ligado a la versión del cómputo (linaje, RT-16) con origen
«calculado». Una elección que no está cargada o un indicador sin metodología se saltan y se informan.
Idempotente: mismo indicador, territorio, periodo y metodología, una sola fila.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from veta.compartido.eventos import EventoDominio
from veta.territorial.dominio.indicadores_electorales import INDICADORES, valor
from veta.territorial.dominio.valores import ValorCanonico

from .consolidar_valores import FilaValor


@dataclass(frozen=True)
class EleccionCargada:
    id: int
    fecha_jornada: date
    version_id: int


class RepositorioIndicadoresElectorales(Protocol):
    def eleccion(self, cargo: str, anio: int) -> EleccionCargada | None: ...
    def resultados(self, eleccion_id: int) -> list[tuple[str, Decimal | None, int | None]]:
        """(cvegeo, participación 0 a 1, lista nominal) del estado y de cada municipio."""
        ...

    def indicador(self, clave: str, fecha: date) -> tuple[int, int] | None:
        """(indicador_id, metodologia_id vigente a la fecha) por clave completa."""
        ...

    def territorios(self, claves: set[str]) -> dict[str, int]: ...
    def guardar_valores(self, filas: Sequence[FilaValor]) -> int: ...
    def publicar(self, evento: EventoDominio) -> bool: ...


def derivar_indicadores_electorales(repo: RepositorioIndicadoresElectorales) -> dict[str, int | str]:
    """Escribe los tres indicadores; devuelve, por clave, cuántos valores escribió o por qué se saltó."""
    informe: dict[str, int | str] = {}
    filas: list[FilaValor] = []
    for definicion in INDICADORES:
        eleccion = repo.eleccion(definicion.cargo, definicion.anio)
        if eleccion is None:
            informe[definicion.clave] = f"sin cómputo de {definicion.cargo} {definicion.anio}"
            continue
        ids = repo.indicador(definicion.clave, eleccion.fecha_jornada)
        if ids is None:
            informe[definicion.clave] = (
                "sin indicador o metodología en el catálogo (corre cargar_indicadores)"
            )
            continue
        resultados = repo.resultados(eleccion.id)
        territorios = repo.territorios({c for c, _, _ in resultados})
        nuevas = [
            FilaValor(
                indicador_id=ids[0],
                territorio_id=territorios[cvegeo],
                metodologia_id=ids[1],
                periodo_inicio=eleccion.fecha_jornada,
                periodo_fin=eleccion.fecha_jornada,
                periodo_etiqueta=str(definicion.anio),
                valor=ValorCanonico(v, None, None, None, None, ()),
                version_id=eleccion.version_id,
                origen="calculado",
            )
            for cvegeo, participacion, lista in resultados
            if cvegeo in territorios and (v := valor(definicion.medida, participacion, lista)) is not None
        ]
        informe[definicion.clave] = len(nuevas)
        filas += nuevas
    if filas:
        total = repo.guardar_valores(filas)
        repo.publicar(
            EventoDominio(
                "oro.indicadores_actualizados",
                {"version_id": filas[0].version_id, "valores": total},
                f"indicadores-electorales:{total}:{filas[0].version_id}",
            )
        )
    return informe
