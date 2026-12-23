"""Rutas electorales de territorial para la SPA (UI-06; RF-M1-06, RF-M1-14; E3, commit 10).

Todas exigen sesión con segundo factor (lo pone la API). Los porcentajes salen como texto decimal exacto,
como fracción de la votación total (0 a 1), con las combinaciones ya repartidas (ADR-017). El mapa sale como
GeoJSON en EPSG:4326 con la leyenda en cuantiles; los colores los pone la interfaz. El «partido» de las rutas
puede ser varias columnas separadas por coma (`pan,pri,prd`): se suman.
"""

import json
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from django.http import HttpRequest
from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from veta.territorial.aplicacion import consultas_electorales as consultas
from veta.territorial.aplicacion.consultas_electorales import EleccionResumen, NoEncontrado, ResultadoLeido
from veta.territorial.dominio import ganadores as reglas_ganadores

from ..orm.consultas_electorales import LectorElectoralOrm
from .territorio import LeyendaSalida, _texto

router = Router(tags=["electoral"])
NO_ENCONTRADO = {404: dict[str, str]}
NOTA_ESTIMADO = (
    "Estimado: la elección se votó con otra cartografía y cada sección se liga por su número a la del marco "
    "vigente (ADR-027)."
)


def _columnas(partido: str) -> list[str]:
    columnas = [c.strip() for c in partido.split(",") if c.strip()]
    if not columnas:
        raise HttpError(400, "Falta el partido")
    return columnas


class PartidoSalida(Schema):
    clave: str
    nombre: str


class EleccionSalida(Schema):
    id: int
    cargo: str
    cargo_nombre: str
    anio: int
    proceso: str
    fecha_jornada: date
    estimado_por_seccion: bool
    partidos: list[PartidoSalida]
    independientes: list[str]
    fuente: str
    version_id: int


class ResumenSalida(Schema):
    total_votos: int
    participacion: str | None
    lista_nominal: int | None = Field(
        default=None,
        description="Lista nominal de la jornada en las casillas con lista (C-23); vacía si no hay",
    )
    casillas: int
    anuladas: int
    actas_rp: int
    marcadas: int
    primero: str | None
    segundo: str | None
    margen: str | None
    estimado: bool
    porcentajes: dict[str, str] = Field(description="Por partido (repartido) y por columna no repartible")


class PropiedadesZona(Schema):
    clave: str
    nombre: str
    valor: str | None = Field(description="Porcentaje del partido elegido (0 a 1); vacío = no compitió")
    clase: int | None
    resumen: ResumenSalida | None


class FeatureZona(Schema):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: dict[str, Any]
    properties: PropiedadesZona


class MetadatosMapaElectoral(Schema):
    eleccion: EleccionSalida
    nivel: str
    partido: list[str]
    leyenda: LeyendaSalida
    estimado: bool
    nota: str | None


class MapaElectoralSalida(Schema):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[FeatureZona]
    metadatos: MetadatosMapaElectoral


class FeatureDistrito(Schema):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: dict[str, Any]
    properties: dict[str, str]


class DistritosSalida(Schema):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[FeatureDistrito]


class ResultadoEleccionSalida(Schema):
    eleccion: EleccionSalida
    resumen: ResumenSalida | None


class ResultadoTerritorioSalida(Schema):
    nivel: str
    clave: str
    nombre: str
    elecciones: list[ResultadoEleccionSalida]


class FilaFuerzaSalida(Schema):
    cvegeo: str
    nombre: str
    valores: dict[str, str | None] = Field(description="Id de la elección → porcentaje")
    promedio: str | None = Field(description="Promedio simple de las elecciones donde compitió")


class FilaActorSalida(Schema):
    eleccion: EleccionSalida
    demarcacion_nivel: str
    demarcacion_clave: str
    demarcacion_nombre: str
    nombre_candidatura: str
    columnas: list[str]
    porcentaje: str | None
    primero: bool


class FuerzaSalida(Schema):
    partido: list[str] | None
    actor: str | None
    elecciones: list[EleccionSalida]
    municipios: list[FilaFuerzaSalida]
    candidaturas: list[FilaActorSalida]


def _eleccion(e: EleccionResumen) -> EleccionSalida:
    return EleccionSalida(
        id=e.id,
        cargo=e.cargo,
        cargo_nombre=e.cargo_nombre,
        anio=e.anio,
        proceso=e.proceso,
        fecha_jornada=e.fecha_jornada,
        estimado_por_seccion=e.estimado_por_seccion,
        partidos=[PartidoSalida(clave=p.clave, nombre=p.nombre) for p in e.partidos],
        independientes=list(e.independientes),
        fuente=e.fuente,
        version_id=e.version_id,
    )


def _resumen(r: ResultadoLeido | None) -> ResumenSalida | None:
    if r is None:
        return None
    return ResumenSalida(
        total_votos=r.total_votos,
        participacion=_texto(r.participacion),
        lista_nominal=r.lista_nominal,
        casillas=r.casillas,
        anuladas=r.anuladas,
        actas_rp=r.actas_rp,
        marcadas=r.marcadas,
        primero=r.primero,
        segundo=r.segundo,
        margen=_texto(r.margen),
        estimado=r.estimado,
        porcentajes={k: _texto(v) or "0" for k, v in r.porcentajes.items()},
    )


@router.get(
    "/electoral/elecciones", response=list[EleccionSalida], summary="Elecciones cargadas, con su boleta"
)
def elecciones(request: HttpRequest) -> list[EleccionSalida]:
    return [_eleccion(e) for e in LectorElectoralOrm().elecciones()]


class ActorSalida(Schema):
    clave: str
    nombre: str


@router.get(
    "/electoral/actores", response=list[ActorSalida], summary="Actores con alguna candidatura importada"
)
def actores(request: HttpRequest) -> list[ActorSalida]:
    return [ActorSalida(clave=c, nombre=n) for c, n in LectorElectoralOrm().actores_con_candidatura()]


@router.get(
    "/mapa/secciones",
    response={200: MapaElectoralSalida, **NO_ENCONTRADO},
    summary="Mapa electoral: municipios del estado o secciones de un municipio, con el % del partido elegido",
)
def mapa_secciones(
    request: HttpRequest,
    eleccion: int = Query(...),
    partido: str = Query(..., max_length=200),
    municipio: str | None = Query(None, pattern=r"^\d{5}$"),
    detalle: int = Query(1, ge=1, le=2, description="1 = vista general, 2 = acercamiento"),
) -> MapaElectoralSalida:
    try:
        mapa = consultas.mapa_electoral(
            eleccion, _columnas(partido), municipio, detalle, LectorElectoralOrm()
        )
    except NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    return MapaElectoralSalida(
        features=[
            FeatureZona(
                id=z.clave,
                geometry=json.loads(z.geojson),
                properties=PropiedadesZona(
                    clave=z.clave,
                    nombre=z.nombre,
                    valor=_texto(z.valor),
                    clase=z.clase,
                    resumen=_resumen(z.resultado),
                ),
            )
            for z in mapa.zonas
        ],
        metadatos=MetadatosMapaElectoral(
            eleccion=_eleccion(mapa.eleccion),
            nivel=mapa.nivel,
            partido=list(mapa.columnas),
            leyenda=LeyendaSalida(
                minimo=_texto(mapa.leyenda.minimo),
                cortes=[c for c in (_texto(c) for c in mapa.leyenda.cortes) if c is not None],
            ),
            estimado=mapa.estimado,
            nota=NOTA_ESTIMADO if mapa.estimado else None,
        ),
    )


@router.get("/mapa/distritos", response=DistritosSalida, summary="Contorno de los distritos locales vigentes")
def mapa_distritos(request: HttpRequest, detalle: int = Query(1, ge=1, le=2)) -> DistritosSalida:
    return DistritosSalida(
        features=[
            FeatureDistrito(
                id=g.clave, geometry=json.loads(g.geojson), properties={"clave": g.clave, "nombre": g.nombre}
            )
            for g in LectorElectoralOrm().geometria_distritos(detalle)
        ]
    )


@router.get(
    "/electoral/resultado/{nivel}/{clave}",
    response={200: ResultadoTerritorioSalida, **NO_ENCONTRADO},
    summary="Resultado de un territorio en cada elección (matriz partido × elección)",
)
def resultado(request: HttpRequest, nivel: str, clave: str) -> ResultadoTerritorioSalida:
    try:
        r = consultas.resultado_territorial(nivel, clave, LectorElectoralOrm())
    except NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    return ResultadoTerritorioSalida(
        nivel=r.nivel,
        clave=r.clave,
        nombre=r.nombre,
        elecciones=[
            ResultadoEleccionSalida(eleccion=_eleccion(e), resumen=_resumen(x)) for e, x in r.por_eleccion
        ],
    )


class GanadorSalida(Schema):
    clave: str = Field(description="Municipio (cvegeo) o número de sección")
    partidos: list[str] = Field(description="Partidos de la planilla, del de más votos propios al de menos")
    principal: str
    independiente: bool
    votos: int
    porcentaje: str = Field(description="De la votación total del territorio (0 a 1)")


class GanadoresSalida(Schema):
    eleccion_id: int
    nivel: Literal["municipio", "seccion"]
    nota: str
    filas: list[GanadorSalida]


NOTA_GANADORES = (
    "Planilla más votada en el cómputo publicado: la coalición se reconoce por sus votos en columnas de "
    "combinación y suma todos sus partidos. No considera resoluciones de tribunales."
)


@router.get(
    "/electoral/ganadores",
    response=GanadoresSalida,
    summary="Planilla más votada por municipio o, con municipio, por sección (C-23)",
)
def ganadores(
    request: HttpRequest,
    eleccion: int = Query(..., ge=1),
    municipio: str | None = Query(None, pattern=r"^\d{5}$"),
) -> GanadoresSalida:
    filas = LectorElectoralOrm().columnas_por_territorio(eleccion, municipio)
    resultado = reglas_ganadores.por_territorio(filas)
    return GanadoresSalida(
        eleccion_id=eleccion,
        nivel="seccion" if municipio else "municipio",
        nota=NOTA_GANADORES,
        filas=[
            GanadorSalida(
                clave=clave,
                partidos=list(g.planilla.partidos),
                principal=g.planilla.principal,
                independiente=g.planilla.independiente,
                votos=g.planilla.votos,
                porcentaje=_texto(
                    (Decimal(g.porcentaje.numerator) / Decimal(g.porcentaje.denominator)).quantize(
                        Decimal("0.000001")
                    )
                )
                or "0",
            )
            for clave, g in sorted(resultado.items())
            if g is not None
        ],
    )


@router.get(
    "/electoral/fuerza",
    response=FuerzaSalida,
    summary="Fuerza territorial por partido (municipio por municipio) o por actor (sus candidaturas)",
)
def fuerza(
    request: HttpRequest,
    partido: str | None = Query(None, max_length=200),
    actor: str | None = Query(None, max_length=100),
) -> FuerzaSalida:
    lector = LectorElectoralOrm()
    if (partido is None) == (actor is None):
        raise HttpError(400, "Pide un partido o un actor, no los dos")
    if partido is not None:
        f = consultas.fuerza_por_partido(_columnas(partido), lector)
        return FuerzaSalida(
            partido=list(f.columnas),
            actor=None,
            elecciones=[_eleccion(e) for e in f.elecciones],
            municipios=[
                FilaFuerzaSalida(
                    cvegeo=m.cvegeo,
                    nombre=m.nombre,
                    valores={str(k): _texto(v) for k, v in m.valores.items()},
                    promedio=_texto(m.promedio),
                )
                for m in f.filas
            ],
            candidaturas=[],
        )
    filas = consultas.fuerza_por_actor(actor or "", lector)
    return FuerzaSalida(
        partido=None,
        actor=actor,
        elecciones=[_eleccion(e) for e in lector.elecciones()],
        municipios=[],
        candidaturas=[
            FilaActorSalida(
                eleccion=_eleccion(c.eleccion),
                demarcacion_nivel=c.demarcacion_nivel,
                demarcacion_clave=c.demarcacion_clave,
                demarcacion_nombre=c.demarcacion_nombre,
                nombre_candidatura=c.nombre_candidatura,
                columnas=list(c.columnas),
                porcentaje=_texto(c.porcentaje),
                primero=c.primero,
            )
            for c in filas
        ],
    )
