"""Totales de una elección por municipio, distrito local o estado, calculados desde las casillas de oro con
el reparto de las combinaciones (ADR-017).

Sirve para comprobar la carga contra los cómputos oficiales del IEEZ (criterio de aceptación de E3): el IEEZ
reparte en partes iguales, así que la comparación se hace con la regla `iguales`; la regla por omisión de
VETA es `proporcional`. Las cuentas son exactas; se redondea solo al mostrar. Las actas de RP y las casillas
anuladas no cuentan (dominio de agregación).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from veta.territorial.dominio.agregacion import CasillaContada, agrupar
from veta.territorial.dominio.boleta import Opcion
from veta.territorial.dominio.reparto import Reparto, repartir

NIVELES = ("municipio", "distrito", "estado")
ENTIDAD = "32"


@dataclass(frozen=True)
class CasillaConVotos:
    seccion: int | None
    cvegeo_mun: str | None
    distrito_local: int | None
    tipo: str
    principio: str
    anulada: bool
    lista_nominal: int | None
    total_votos: int | None
    votos: list[tuple[Opcion, int]]
    marcada: bool = False


class LectorResultados(Protocol):
    def casillas_con_votos(self, cargo: str, anio: int) -> list[CasillaConVotos]: ...


def totales(cargo: str, anio: int, nivel: str, regla: str, lector: LectorResultados) -> Mapping[str, Reparto]:
    if nivel not in NIVELES:
        raise ValueError(f"El nivel «{nivel}» no es uno de {', '.join(NIVELES)}")
    contadas = [
        CasillaContada(
            reparto=repartir(c.votos, regla),
            total_votos=c.total_votos or 0,
            tipo=c.tipo,
            principio=c.principio,
            seccion=c.seccion,
            municipio=c.cvegeo_mun,
            lista_nominal=c.lista_nominal,
            anulada=c.anulada,
            distrito_local=c.distrito_local,
        )
        for c in lector.casillas_con_votos(cargo, anio)
    ]
    if nivel == "municipio":
        return agrupar(contadas, lambda c: c.municipio)
    if nivel == "distrito":
        return agrupar(contadas, lambda c: None if c.distrito_local is None else str(c.distrito_local))
    return agrupar(contadas, lambda c: ENTIDAD)
