"""Caso de uso: importar candidaturas desde un CSV (E3, commit 9; Plan, «E3 en curso»).

El CSV sale de los registros de candidaturas del IEEZ (extracción fuera de VETA, en
`datos_publicos/ieez/derivados/`) y vive fuera del repositorio (R9). Solo quien encabeza: gubernatura,
presidencia municipal y diputación de mayoría (propietario); sin suplentes, sindicaturas, regidurías ni RP
(R4). Se corrige después en el panel.

Columnas: `cargo` (D-22), `anio`, `demarcacion_nivel` (`estado`, `municipio` o `distrito_local`, según el
cargo), `demarcacion_clave` (`32`, clave del municipio o número de distrito), `partidos` (siglas en
minúsculas separadas por `;`, las de la boleta de esa elección), `opcion_columna` (solo independientes:
`CAND_IND_n`), `nombre_candidatura` y `actor_clave` (opcional: un actor del catálogo).

Todo o nada: si una fila tiene un error, no se importa ninguna y se dice cuáles fallaron. Repetir la
importación actualiza (misma elección, demarcación y nombre).
"""

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import IO, Protocol

COLUMNAS = (
    "cargo",
    "anio",
    "demarcacion_nivel",
    "demarcacion_clave",
    "partidos",
    "opcion_columna",
    "nombre_candidatura",
    "actor_clave",
)
NIVEL_DEL_CARGO = {"gubernatura": "estado", "ayuntamiento": "municipio", "diputacion_local": "distrito_local"}


@dataclass(frozen=True)
class CandidaturaParaGuardar:
    eleccion_id: int
    demarcacion_nivel: str
    demarcacion_clave: str
    partidos: tuple[str, ...]
    opcion_columna: str | None
    nombre_candidatura: str
    actor_clave: str | None


@dataclass
class ContextoCandidaturas:
    """Lo que hace falta para validar: elecciones, sus partidos e independientes, municipios y actores."""

    elecciones: dict[tuple[str, int], int]
    partidos: dict[int, set[str]]
    independientes: dict[int, set[str]]
    municipios: set[str]
    distritos: int
    actores: set[str]


@dataclass(frozen=True)
class ErrorFila:
    fila: int
    detalle: str


@dataclass
class ResultadoImportacion:
    guardadas: int = 0
    errores: list[ErrorFila] = field(default_factory=list)


class RepositorioCandidaturas(Protocol):
    def contexto_candidaturas(self) -> ContextoCandidaturas: ...

    def guardar_candidaturas(self, filas: list[CandidaturaParaGuardar], fuente: str) -> int: ...


@dataclass(frozen=True)
class CsvLeido:
    encabezados: tuple[str, ...]
    filas: list[dict[str, str]]


def leer_csv(archivo: IO[str]) -> CsvLeido:
    lector = csv.DictReader(archivo)
    filas = [{k.strip(): (v or "").strip() for k, v in f.items() if k is not None} for f in lector]
    return CsvLeido(tuple(c.strip() for c in lector.fieldnames or ()), filas)


def _validar(fila: Mapping[str, str], contexto: ContextoCandidaturas) -> CandidaturaParaGuardar | str:
    cargo = fila["cargo"]
    try:
        anio = int(fila["anio"])
    except ValueError:
        return f"El año «{fila['anio']}» no es un número"
    eleccion_id = contexto.elecciones.get((cargo, anio))
    if eleccion_id is None:
        return f"No hay elección de {cargo} {anio} en oro"
    nivel, clave = fila["demarcacion_nivel"], fila["demarcacion_clave"]
    if NIVEL_DEL_CARGO.get(cargo) != nivel:
        return f"La demarcación de {cargo} es «{NIVEL_DEL_CARGO.get(cargo)}», no «{nivel}»"
    if nivel == "municipio" and clave not in contexto.municipios:
        return f"El municipio «{clave}» no está en el catálogo"
    if nivel == "distrito_local" and not (clave.isdigit() and 1 <= int(clave) <= contexto.distritos):
        return f"El distrito «{clave}» no está entre 1 y {contexto.distritos}"
    if nivel == "estado" and clave != "32":
        return f"La clave del estado es «32», no «{clave}»"
    partidos = tuple(p.strip().lower() for p in fila["partidos"].split(";") if p.strip())
    ajenos = [p for p in partidos if p not in contexto.partidos.get(eleccion_id, set())]
    if ajenos:
        return f"Partidos que no están en la boleta de {cargo} {anio}: {', '.join(ajenos)}"
    columna = fila["opcion_columna"] or None
    if columna is not None and columna not in contexto.independientes.get(eleccion_id, set()):
        return f"«{columna}» no es una candidatura independiente de {cargo} {anio}"
    if not partidos and columna is None:
        return "Falta quién la postula: partidos o la columna del independiente"
    if not fila["nombre_candidatura"]:
        return "Falta el nombre de quien encabeza"
    actor = fila["actor_clave"] or None
    if actor is not None and actor not in contexto.actores:
        return f"El actor «{actor}» no está en el catálogo"
    return CandidaturaParaGuardar(
        eleccion_id, nivel, clave, partidos, columna, fila["nombre_candidatura"], actor
    )


def importar_candidaturas(
    csv_leido: CsvLeido, *, fuente: str, repo: RepositorioCandidaturas
) -> ResultadoImportacion:
    faltantes = [c for c in COLUMNAS if c not in csv_leido.encabezados]
    if faltantes:
        return ResultadoImportacion(errores=[ErrorFila(1, f"Faltan columnas: {', '.join(faltantes)}")])
    contexto = repo.contexto_candidaturas()
    validas: list[CandidaturaParaGuardar] = []
    errores: list[ErrorFila] = []
    for numero, fila in enumerate(csv_leido.filas, start=2):
        resultado = _validar(fila, contexto)
        if isinstance(resultado, str):
            errores.append(ErrorFila(numero, resultado))
        else:
            validas.append(resultado)
    if errores:
        return ResultadoImportacion(errores=errores)
    return ResultadoImportacion(guardadas=repo.guardar_candidaturas(validas, fuente))


def lineas_de_error(errores: Iterable[ErrorFila]) -> list[str]:
    return [f"fila {e.fila}: {e.detalle}" for e in errores]
