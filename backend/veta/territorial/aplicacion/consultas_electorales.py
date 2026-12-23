"""Consultas electorales para la API y la pantalla UI-06 (E3, commit 10; RF-M1-06, RF-M1-14).

Leen `lectura.resultado_territorio` (resultados ya repartidos, ADR-017), la geometría y oro. Los porcentajes
son fracciones de la votación total (0 a 1), en decimal exacto. Un partido «elegido» puede ser varias
columnas a la vez (un partido, varios partidos de una coalición o un independiente): su porcentaje es la suma.
Una columna que no aparece en un territorio no compitió ahí: su valor es vacío, no cero.

- **Mapa:** el estado muestra municipios; con un municipio, sus secciones del marco provisional (las de 2021
  se ligan por número y van marcadas como estimadas). Leyenda por cuantiles (quintiles) de los valores.
- **Resultado de un territorio:** el resumen de cada elección, para la matriz partido × elección.
- **Fuerza por partido:** porcentaje por municipio en cada elección y su promedio simple (el ponderado por
  campaña llega en E4).
- **Fuerza por actor:** el porcentaje de los partidos que postularon a cada candidatura del actor en su
  demarcación. Describe resultados publicados: no es una predicción (R10, R11).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from veta.territorial.dominio.leyenda import Leyenda, clase_de, cortes_cuantiles

NIVELES = ("estado", "municipio", "distrito", "seccion")
NIVEL_DE_DEMARCACION = {"estado": "estado", "municipio": "municipio", "distrito_local": "distrito"}


class NoEncontrado(LookupError):
    pass


@dataclass(frozen=True)
class PartidoLeido:
    clave: str
    nombre: str


@dataclass(frozen=True)
class EleccionResumen:
    id: int
    cargo: str
    cargo_nombre: str
    anio: int
    proceso: str
    fecha_jornada: date
    estimado_por_seccion: bool
    partidos: tuple[PartidoLeido, ...]
    independientes: tuple[str, ...]
    fuente: str
    version_id: int


@dataclass(frozen=True)
class ResultadoLeido:
    eleccion_id: int
    nivel: str
    clave: str
    municipio: str | None
    estimado: bool
    total_votos: int
    participacion: Decimal | None
    casillas: int
    anuladas: int
    actas_rp: int
    marcadas: int
    porcentajes: dict[str, Decimal]
    votos: dict[str, Decimal]
    primero: str | None
    segundo: str | None
    margen: Decimal | None
    lista_nominal: int | None = None  # la de la jornada (C-23)


@dataclass(frozen=True)
class GeometriaClave:
    clave: str
    nombre: str
    geojson: str


@dataclass(frozen=True)
class CandidaturaLeida:
    eleccion_id: int
    demarcacion_nivel: str
    demarcacion_clave: str
    partidos: tuple[str, ...]
    opcion_columna: str | None
    nombre_candidatura: str


class LectorElectoral(Protocol):
    def elecciones(self) -> list[EleccionResumen]: ...

    def resultados(
        self,
        nivel: str,
        *,
        eleccion_id: int | None = None,
        clave: str | None = None,
        municipio: str | None = None,
    ) -> list[ResultadoLeido]: ...

    def geometria_municipios(self, detalle: int) -> list[GeometriaClave]: ...

    def geometria_secciones(self, municipio: str, detalle: int) -> list[GeometriaClave]: ...

    def nombre_territorio(self, nivel: str, clave: str) -> str | None: ...

    def nombres_municipios(self) -> dict[str, str]: ...

    def candidaturas_de_actor(self, actor: str) -> list[CandidaturaLeida]: ...

    def actores_con_candidatura(self) -> list[tuple[str, str]]:
        """Clave y nombre de los actores que tienen alguna candidatura."""
        ...


def porcentaje_de(resultado: ResultadoLeido, columnas: Sequence[str]) -> Decimal | None:
    presentes = [resultado.porcentajes[c] for c in columnas if c in resultado.porcentajes]
    return sum(presentes, Decimal(0)) if presentes else None


def _eleccion(eleccion_id: int, lector: LectorElectoral) -> EleccionResumen:
    eleccion = next((e for e in lector.elecciones() if e.id == eleccion_id), None)
    if eleccion is None:
        raise NoEncontrado(f"No hay elección {eleccion_id}")
    return eleccion


@dataclass(frozen=True)
class ZonaMapa:
    clave: str
    nombre: str
    geojson: str
    resultado: ResultadoLeido | None
    valor: Decimal | None
    clase: int | None


@dataclass(frozen=True)
class MapaElectoral:
    eleccion: EleccionResumen
    nivel: str
    columnas: tuple[str, ...]
    zonas: list[ZonaMapa]
    leyenda: Leyenda
    estimado: bool


def mapa_electoral(
    eleccion_id: int, columnas: Sequence[str], municipio: str | None, detalle: int, lector: LectorElectoral
) -> MapaElectoral:
    eleccion = _eleccion(eleccion_id, lector)
    if municipio is None:
        nivel, geometrias = "municipio", lector.geometria_municipios(detalle)
    else:
        nivel, geometrias = "seccion", lector.geometria_secciones(municipio, detalle)
    resultados = {r.clave: r for r in lector.resultados(nivel, eleccion_id=eleccion_id, municipio=municipio)}
    valores = {
        g.clave: porcentaje_de(resultados[g.clave], columnas) if g.clave in resultados else None
        for g in geometrias
    }
    leyenda = cortes_cuantiles(valores.values())
    zonas = [
        ZonaMapa(
            g.clave,
            g.nombre,
            g.geojson,
            resultados.get(g.clave),
            valores[g.clave],
            clase_de(valores[g.clave], leyenda),
        )
        for g in geometrias
    ]
    estimado = nivel == "seccion" and eleccion.estimado_por_seccion
    return MapaElectoral(eleccion, nivel, tuple(columnas), zonas, leyenda, estimado)


@dataclass(frozen=True)
class ResultadoTerritorial:
    nivel: str
    clave: str
    nombre: str
    por_eleccion: list[tuple[EleccionResumen, ResultadoLeido | None]]


def resultado_territorial(nivel: str, clave: str, lector: LectorElectoral) -> ResultadoTerritorial:
    if nivel not in NIVELES:
        raise NoEncontrado(f"El nivel «{nivel}» no es uno de {', '.join(NIVELES)}")
    resultados = {r.eleccion_id: r for r in lector.resultados(nivel, clave=clave)}
    if not resultados:
        raise NoEncontrado(f"No hay resultados para {nivel} {clave}")
    nombre = lector.nombre_territorio(nivel, clave) or clave
    return ResultadoTerritorial(
        nivel, clave, nombre, [(e, resultados.get(e.id)) for e in lector.elecciones()]
    )


@dataclass(frozen=True)
class FilaFuerza:
    cvegeo: str
    nombre: str
    valores: dict[int, Decimal | None]
    promedio: Decimal | None


@dataclass(frozen=True)
class FuerzaPartido:
    columnas: tuple[str, ...]
    elecciones: list[EleccionResumen]
    filas: list[FilaFuerza]


def fuerza_por_partido(columnas: Sequence[str], lector: LectorElectoral) -> FuerzaPartido:
    elecciones = lector.elecciones()
    por_municipio: dict[str, dict[int, Decimal | None]] = {}
    for r in lector.resultados("municipio"):
        por_municipio.setdefault(r.clave, {})[r.eleccion_id] = porcentaje_de(r, columnas)
    nombres = lector.nombres_municipios()
    filas = []
    for cvegeo in sorted(por_municipio):
        valores = {e.id: por_municipio[cvegeo].get(e.id) for e in elecciones}
        presentes = [v for v in valores.values() if v is not None]
        promedio = sum(presentes, Decimal(0)) / len(presentes) if presentes else None
        filas.append(FilaFuerza(cvegeo, nombres.get(cvegeo, cvegeo), valores, promedio))
    return FuerzaPartido(tuple(columnas), elecciones, filas)


@dataclass(frozen=True)
class FuerzaActor:
    eleccion: EleccionResumen
    demarcacion_nivel: str
    demarcacion_clave: str
    demarcacion_nombre: str
    nombre_candidatura: str
    columnas: tuple[str, ...]
    porcentaje: Decimal | None
    primero: bool


def fuerza_por_actor(actor: str, lector: LectorElectoral) -> list[FuerzaActor]:
    elecciones = {e.id: e for e in lector.elecciones()}
    filas = []
    for c in lector.candidaturas_de_actor(actor):
        nivel = NIVEL_DE_DEMARCACION[c.demarcacion_nivel]
        columnas = (*c.partidos, *([c.opcion_columna] if c.opcion_columna else []))
        resultado = next(
            iter(lector.resultados(nivel, eleccion_id=c.eleccion_id, clave=c.demarcacion_clave)), None
        )
        porcentaje = porcentaje_de(resultado, columnas) if resultado else None
        filas.append(
            FuerzaActor(
                eleccion=elecciones[c.eleccion_id],
                demarcacion_nivel=c.demarcacion_nivel,
                demarcacion_clave=c.demarcacion_clave,
                demarcacion_nombre=lector.nombre_territorio(nivel, c.demarcacion_clave)
                or c.demarcacion_clave,
                nombre_candidatura=c.nombre_candidatura,
                columnas=columnas,
                porcentaje=porcentaje,
                primero=bool(resultado and resultado.primero in columnas),
            )
        )
    return filas
