"""Caso de uso: pasar la lista nominal por sección del DERFE (INE) de plata a oro (E3, commit 7).

Escucha `plata.conjunto_validado` (cargas completas o parciales). Cada sección se liga por su número a la
sección del marco provisional de su entidad (`mgs_32`) y se guarda con la fecha de corte de la versión (la de
obtención si la ficha no la trae, con aviso). Solo conteos agregados (R1).

Avisos (la carga de esta consolidación en `plata.carga`, regla `REGLA_LISTA`):
- residentes en el extranjero (sección 0): no tienen sección y no pasan a oro;
- secciones que no están en el marco;
- secciones del marco sin lista nominal.

La participación de cada elección usa la lista nominal de sus propias casillas (Plan, «E3 en curso»); esta
tabla sirve para el contexto por sección y para E4.
"""

from collections import defaultdict
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.cargas_externas import IncidenciaExterna
from veta.ingesta.aplicacion.consultas import LectorConfigurado, LinajeVersion, ListaNominalLeida
from veta.territorial.aplicacion.consolidar_electoral import (
    Cargas,
    CargasIngesta,
    MarcoInexistente,
    Operacion,
    Publicador,
)
from veta.territorial.aplicacion.consolidar_marco import ACUERDO_PROVISIONAL
from veta.territorial.puertos.electoral import SeccionDelMarco

Transaccion = Callable[[], AbstractContextManager[Any]]

REGLA_LISTA = "territorial.lista_nominal-1"
EVENTO_LISTA_ACTUALIZADA = "oro.lista_nominal_actualizada"
_MUESTRA = 20


@dataclass(frozen=True)
class ListaParaGuardar:
    seccion_id: int
    total: int
    hombres: int | None
    mujeres: int | None
    no_binario: int | None


class LectorLista(Protocol):
    def es_lista_nominal(self, version_id: int) -> bool: ...

    def lista_nominal(self, version_id: int) -> list[ListaNominalLeida]: ...

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None: ...


class RepositorioListaNominal(Protocol):
    def marco_id(self, cve_ent: str, acuerdo: str) -> int | None: ...

    def secciones_del_marco(self, marco_id: int) -> dict[int, SeccionDelMarco]: ...

    def guardar_lista_nominal(
        self, fecha_corte: date, version_id: int, filas: Sequence[ListaParaGuardar]
    ) -> int:
        """Crea o actualiza la lista nominal de cada sección para esa fecha de corte."""
        ...


@dataclass(frozen=True)
class ResultadoLista:
    estado: str
    secciones: int


def _aviso(regla: str, detalle: str) -> IncidenciaExterna:
    return IncidenciaExterna(regla=regla, detalle=detalle, accion="avisar", alcance="archivo")


def _lista(numeros: Sequence[int]) -> str:
    muestra = ", ".join(str(n) for n in sorted(numeros)[:_MUESTRA])
    return muestra + ("…" if len(numeros) > _MUESTRA else "")


def consolidar_lista_nominal(
    version_id: int,
    *,
    repo: RepositorioListaNominal,
    lector: LectorLista | None = None,
    cargas: Cargas | None = None,
    operacion: Publicador | None = None,
    transaccion: Transaccion = nullcontext,
) -> ResultadoLista | None:
    lector = lector or LectorConfigurado()
    cargas = cargas or CargasIngesta()
    operacion = operacion or Operacion()
    if not lector.es_lista_nominal(version_id) or cargas.carga_existente(version_id, REGLA_LISTA):
        return None
    filas = lector.lista_nominal(version_id)
    linaje = lector.linaje_de_version(version_id)
    if linaje is None:
        raise LookupError(f"La versión {version_id} no existe")
    incidencias: list[IncidenciaExterna] = []
    fecha_corte = linaje.fecha_corte
    if fecha_corte is None:
        fecha_corte = linaje.fecha_obtencion.date()
        incidencias.append(
            _aviso(
                "ficha_faltante", f"La versión no trae fecha de corte: se usa la de obtención ({fecha_corte})"
            )
        )

    por_entidad: dict[str, list[ListaNominalLeida]] = defaultdict(list)
    for fila in filas:
        por_entidad[fila.cve_ent].append(fila)
    guardar: list[ListaParaGuardar] = []
    for cve_ent, propias in sorted(por_entidad.items()):
        marco_id = repo.marco_id(cve_ent, ACUERDO_PROVISIONAL)
        if marco_id is None:
            raise MarcoInexistente(f"Falta el marco provisional de la entidad {cve_ent}")
        secciones = repo.secciones_del_marco(marco_id)
        extranjero = sum(f.total for f in propias if f.seccion is None)
        if extranjero:
            incidencias.append(
                _aviso(
                    "clave_inexistente",
                    f"Entidad {cve_ent}: {extranjero:,} personas residentes en el extranjero en la lista "
                    "nominal; no tienen sección y no pasan a oro",
                )
            )
        fuera = [f.seccion for f in propias if f.seccion is not None and f.seccion not in secciones]
        if fuera:
            incidencias.append(
                _aviso(
                    "seccion_fuera_del_marco",
                    f"Entidad {cve_ent}: {len(fuera)} secciones de la lista nominal no están en el marco: "
                    + _lista(fuera),
                )
            )
        con_lista = {f.seccion for f in propias}
        sin_lista = [n for n in secciones if n not in con_lista]
        if sin_lista:
            incidencias.append(
                _aviso(
                    "territorio_faltante_o_duplicado",
                    f"Entidad {cve_ent}: {len(sin_lista)} secciones del marco no tienen lista nominal: "
                    + _lista(sin_lista),
                )
            )
        guardar.extend(
            ListaParaGuardar(secciones[f.seccion].id, f.total, f.hombres, f.mujeres, f.no_binario)
            for f in propias
            if f.seccion is not None and f.seccion in secciones
        )

    with transaccion():
        guardadas = repo.guardar_lista_nominal(fecha_corte, version_id, guardar)
        estado = cargas.registrar(
            version_id,
            REGLA_LISTA,
            filas_leidas=len(filas),
            filas_cargadas=guardadas,
            incidencias=incidencias,
        )
        operacion.publicar(
            EventoDominio(
                EVENTO_LISTA_ACTUALIZADA,
                {"version_id": version_id, "secciones": guardadas},
                f"lista_nominal:{version_id}",
            )
        )
    return ResultadoLista(estado, guardadas)
