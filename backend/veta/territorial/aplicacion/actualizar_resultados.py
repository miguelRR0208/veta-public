"""Caso de uso: calcular la tabla de lectura `lectura.resultado_territorio` desde las casillas de oro (E3,
commit 8; ADR-014, ADR-017).

El reparto de las combinaciones se hace en el dominio (fracciones exactas, casilla por casilla), no en SQL:
así hay una sola regla. Se calcula por elección en cuatro niveles: estado, municipio, distrito local y
sección. La sección de 2021 se marca como estimada: se liga por número al marco provisional (ADR-027).

Escucha `oro.electoral_actualizado`. Recalcular da lo mismo: reemplaza las filas de cada elección. La regla
de reparto es la de omisión (`proporcional`); la de cada campaña llega con su configuración en E4.
"""

from collections import defaultdict
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Protocol

from veta.territorial.aplicacion.totales_electorales import CasillaConVotos
from veta.territorial.dominio.agregacion import CasillaContada
from veta.territorial.dominio.reparto import repartir
from veta.territorial.dominio.resultados import ResultadoAgregado, agregar

PROCESO_ESTIMADO = "2020-2021"
NIVELES = ("estado", "municipio", "distrito", "seccion")


@dataclass(frozen=True)
class EleccionLeida:
    id: int
    cve_ent: str
    cargo: str
    anio: int
    proceso: str


@dataclass(frozen=True)
class FilaResultado:
    nivel: str
    clave: str
    municipio: str | None  # municipio de la sección (vacío en los demás niveles)
    estimado: bool
    resultado: ResultadoAgregado


class RepositorioResultados(Protocol):
    def elecciones(self) -> list[EleccionLeida]: ...

    def casillas_de_eleccion(self, eleccion_id: int) -> list[CasillaConVotos]: ...

    def reemplazar_resultados_lectura(self, eleccion_id: int, filas: Sequence[FilaResultado]) -> int: ...


def _contada(c: CasillaConVotos, regla: str) -> CasillaContada:
    return CasillaContada(
        reparto=repartir(c.votos, regla),
        total_votos=c.total_votos or 0,
        tipo=c.tipo,
        principio=c.principio,
        seccion=c.seccion,
        municipio=c.cvegeo_mun,
        lista_nominal=c.lista_nominal,
        anulada=c.anulada,
        distrito_local=c.distrito_local,
        marcada=c.marcada,
    )


def _grupos(
    casillas: Sequence[tuple[CasillaConVotos, CasillaContada]],
    clave: Callable[[CasillaConVotos], Hashable | None],
) -> dict[Hashable, list[tuple[CasillaConVotos, CasillaContada]]]:
    grupos: dict[Hashable, list[tuple[CasillaConVotos, CasillaContada]]] = defaultdict(list)
    for par in casillas:
        llave = clave(par[0])
        if llave is not None:
            grupos[llave].append(par)
    return grupos


def filas_de_eleccion(
    eleccion: EleccionLeida, casillas: Sequence[CasillaConVotos], regla: str = "proporcional"
) -> list[FilaResultado]:
    pares = [(c, _contada(c, regla)) for c in casillas]
    estimado = eleccion.proceso == PROCESO_ESTIMADO
    filas = [FilaResultado("estado", eleccion.cve_ent, None, False, agregar([p[1] for p in pares]))]
    for nivel, clave in (("municipio", lambda c: c.cvegeo_mun), ("distrito", lambda c: c.distrito_local)):
        for llave, grupo in sorted(_grupos(pares, clave).items(), key=lambda g: str(g[0])):
            filas.append(FilaResultado(nivel, str(llave), None, False, agregar([p[1] for p in grupo])))
    for numero, grupo in sorted(_grupos(pares, lambda c: c.seccion).items(), key=lambda g: int(str(g[0]))):
        municipio = next((p[0].cvegeo_mun for p in grupo if p[0].cvegeo_mun), None)
        filas.append(
            FilaResultado("seccion", str(numero), municipio, estimado, agregar([p[1] for p in grupo]))
        )
    return filas


def actualizar_resultados(
    *, repo: RepositorioResultados, elecciones: set[int] | None = None, regla: str = "proporcional"
) -> dict[int, int]:
    """Recalcula la lectura de las elecciones pedidas (todas si no se dice); devuelve filas por elección."""
    guardadas: dict[int, int] = {}
    for eleccion in repo.elecciones():
        if elecciones is not None and eleccion.id not in elecciones:
            continue
        filas = filas_de_eleccion(eleccion, repo.casillas_de_eleccion(eleccion.id), regla)
        guardadas[eleccion.id] = repo.reemplazar_resultados_lectura(eleccion.id, filas)
    return guardadas
