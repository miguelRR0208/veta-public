"""Caso de uso: comparar territorios (E7, Sesión 3, RF-M1-05, UI-05, Q10, R11).

Lee las cifras de lectura de cada territorio y del estado, y las pasa al dominio para que
muestre los mismos indicadores y periodos en cada columna. Los indicadores pedidos que no
tienen cifras quedan como sin dato con su motivo (nunca se esconden). El estado puede ser
un territorio comparado más, o solo el contexto de los indicadores estatales (Q10).
"""

from dataclasses import dataclass
from typing import Any

from veta.territorial.aplicacion.consultas_lectura import NoEncontrado
from veta.territorial.dominio.comparar import (
    FilaComparada,
    ValorComparado,
    comparar,
)
from veta.territorial.puertos.lectura import LectorLectura


@dataclass(frozen=True)
class TerritorioComparado:
    cvegeo: str
    nombre: str
    nivel: str


@dataclass(frozen=True)
class FilaComparacion:
    indicador: str
    nombre: str
    unidad: str | None
    periodo: str | None
    es_estatal: bool
    fuente: str | None
    motivo: str | None
    valores: tuple[ValorComparado, ...]


@dataclass(frozen=True)
class ResultadoComparacion:
    territorios: tuple[TerritorioComparado, ...]
    filas: tuple[FilaComparacion, ...]


def comparar_territorios(
    territorios: list[str],
    indicadores: list[str] | None,
    *,
    lector: LectorLectura,
    sin_dato: list[dict[str, Any]] | None = None,
) -> ResultadoComparacion:
    """Compara de 2 a 4 territorios con los mismos indicadores y periodos."""
    detalles = []
    for cvegeo in territorios:
        detalle = lector.territorio(cvegeo)
        if detalle is None:
            raise NoEncontrado(f"El territorio {cvegeo} no está en el catálogo")
        detalles.append(detalle)
    cifras = {cvegeo: lector.cifras_historicas_de_territorio(cvegeo) for cvegeo in territorios}
    estatales = lector.cifras_historicas_de_territorio("32")
    if "32" in territorios:
        estatales = []  # el estado se compara como territorio, no como contexto
    meta = {i.clave: i for i in lector.indicadores()}
    semillas = {f["indicador"]: f for f in (sin_dato or [])}
    filas_dominio = comparar(territorios, cifras, estatales, sin_dato=sin_dato)
    filas: list[FilaComparacion] = []
    for fila in filas_dominio:
        if indicadores is not None and fila.indicador not in indicadores:
            continue
        info = meta.get(fila.indicador)
        semilla = semillas.get(fila.indicador, {})
        filas.append(
            FilaComparacion(
                indicador=fila.indicador,
                nombre=info.nombre if info is not None else str(semilla.get("nombre") or fila.indicador),
                unidad=info.unidad if info is not None else None,
                periodo=fila.periodo,
                es_estatal=fila.es_estatal,
                fuente=_fuente(fila),
                motivo=fila.motivo,
                valores=fila.valores,
            )
        )
    if indicadores is not None:
        for clave in indicadores:
            if clave not in {f.indicador for f in filas}:
                semilla = semillas.get(clave, {})
                filas.append(
                    FilaComparacion(
                        indicador=clave,
                        nombre=str(semilla.get("nombre") or clave),
                        unidad=None,
                        periodo=None,
                        es_estatal=False,
                        fuente=None,
                        motivo=semilla.get("motivo"),
                        valores=tuple(
                            ValorComparado(
                                territorio=c,
                                valor=None,
                                presentacion="sin_dato",
                                motivo=semilla.get("motivo"),
                            )
                            for c in territorios
                        ),
                    )
                )
        filas.sort(key=lambda f: f.indicador)
    return ResultadoComparacion(
        territorios=tuple(
            TerritorioComparado(cvegeo=d.cvegeo, nombre=d.nombre, nivel=d.nivel) for d in detalles
        ),
        filas=tuple(filas),
    )


def _fuente(fila: FilaComparada) -> str | None:
    for valor in fila.valores:
        if valor.fuente:
            return valor.fuente
    return None
