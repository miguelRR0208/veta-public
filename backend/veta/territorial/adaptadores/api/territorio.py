"""Rutas de territorial para la SPA: búsqueda, indicadores, mapa, ficha y linaje de un dato (UI-03, UI-04).

Todas exigen sesión con segundo factor (lo pone la API). La campaña activa la fija el middleware de plataforma
en `request.campanas_contexto`; aquí solo se lee. Las cifras salen como texto decimal exacto (sin pasar por
flotantes) y el mapa como GeoJSON en EPSG:4326, con la leyenda en cuantiles; los colores los pone la interfaz.
"""

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from django.http import HttpRequest
from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from veta.ingesta.aplicacion.consultas import LectorConfigurado
from veta.territorial.aplicacion import consultas_lectura as consultas
from veta.territorial.aplicacion.consultas_lectura import NoEncontrado
from veta.territorial.puertos.lectura import (
    CifraLeida,
    GeometriaLeida,
    IndicadorLeido,
    TerritorioDetalle,
    TerritorioResumen,
)

from ..orm.consultas_lectura import LectorLecturaOrm
from ..orm.semillas_sin_dato import leer as leer_sin_dato

router = Router(tags=["territorial"])
NO_ENCONTRADO = {404: dict[str, str]}


def _campana(request: HttpRequest) -> int | None:
    contexto = getattr(request, "campanas_contexto", [])
    return contexto[0] if contexto else None


def _texto(valor: Decimal | None) -> str | None:
    """Decimal exacto como texto, sin ceros de relleno ni notación científica."""
    if valor is None:
        return None
    normalizado = valor.normalize()
    return format(normalizado if normalizado != 0 else Decimal(0), "f")


# ---------------------------------------------------------------------------------------------- esquemas


class TerritorioSalida(Schema):
    cvegeo: str
    nombre: str
    nivel: str
    padre: str | None


class TerritorioDetalleSalida(TerritorioSalida):
    area_km2: str | None
    cabecera: str | None
    localidades: int | None = Field(description="Localidades del ITER 2020; vacío si no está cargado")


class IndicadorSalida(Schema):
    clave: str
    nombre: str
    definicion: str
    unidad: str
    denominador: str | None
    sentido: str


class IndicadorMenuSalida(IndicadorSalida):
    con_datos: bool
    en_mapa: bool
    por_defecto: bool


class TemaMenuSalida(Schema):
    clave: str
    nombre: str
    indicadores: list[IndicadorMenuSalida]


class AmbitoMenuSalida(Schema):
    clave: str
    nombre: str
    es_contexto: bool
    temas: list[TemaMenuSalida]


class LeyendaSalida(Schema):
    metodo: Literal["cuantiles"] = "cuantiles"
    minimo: str | None
    cortes: list[str] = Field(description="Límite superior (inclusivo) de cada clase, de menor a mayor")


class MarcaSalida(Schema):
    clave: str
    nombre: str


class PropiedadesMunicipio(Schema):
    cvegeo: str
    nombre: str
    valor: str | None
    clase: int | None = Field(description="Clase de la leyenda (0 = la de valores más bajos)")
    lugar_estatal: int | None
    total_lugares: int | None
    marcas: list[str]
    dato_id: int | None


class FeatureMunicipio(Schema):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: dict[str, Any]
    properties: PropiedadesMunicipio


class MetadatosMapa(Schema):
    indicador: IndicadorSalida
    periodo: str | None
    fuente: str | None
    fecha_corte: date | None
    fecha_publicacion: date | None
    valor_estatal: str | None
    metodologia_version: str | None
    nota_metodologia: str | None
    leyenda: LeyendaSalida
    marcas: list[MarcaSalida]


class PropiedadesTerritorio(Schema):
    cvegeo: str
    nombre: str


class FeatureTerritorio(Schema):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: dict[str, Any]
    properties: PropiedadesTerritorio


class ColeccionTerritorios(Schema):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[FeatureTerritorio]


class ContornoSalida(Schema):
    entidades: ColeccionTerritorios
    municipios: ColeccionTerritorios


class MapaSalida(Schema):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[FeatureMunicipio]
    metadatos: MetadatosMapa


class CifraSalida(Schema):
    dato_id: int
    distribucion: list[str] = Field(
        default_factory=list,
        description="Valores municipales de la entidad (mismo indicador, periodo y metodología), ascendentes",
    )
    indicador: IndicadorSalida
    periodo: str
    valor: str | None
    cv: str | None
    limite_inferior: str | None
    limite_superior: str | None
    marcas: list[MarcaSalida]
    valor_estatal: str | None
    diferencia_estatal: str | None
    lugar_estatal: int | None
    total_lugares: int | None
    periodo_anterior: str | None
    valor_anterior: str | None
    cambio: str | None
    fuente: str | None
    fecha_corte: date | None
    metodologia_version: str
    nota_metodologia: str | None


class TemaFichaSalida(Schema):
    clave: str
    nombre: str
    cifras: list[CifraSalida]


class SinDatoSalida(Schema):
    indicador: str
    nombre: str
    motivo: str
    presentacion: str


class AmbitoFichaSalida(Schema):
    clave: str
    nombre: str
    es_contexto: bool
    temas: list[TemaFichaSalida]
    sin_dato: list[SinDatoSalida] = []


class FichaSalida(Schema):
    territorio: TerritorioDetalleSalida
    ambitos: list[AmbitoFichaSalida]


class FuenteSalida(Schema):
    clave: str
    institucion: str
    siglas: str | None
    licencia: str
    atribucion: str | None


class ArchivoSalida(Schema):
    conjunto: str
    nombre_original: str
    sha256: str
    bytes: int
    mecanismo: str
    fecha_publicacion: date | None
    fecha_corte: date | None
    fecha_obtencion: datetime


class MetodologiaSalida(Schema):
    version: str
    nota: str | None


class DatoSalida(Schema):
    cifra: CifraSalida
    territorio: TerritorioDetalleSalida
    metodologia: MetodologiaSalida
    fuente: FuenteSalida | None
    archivo: ArchivoSalida | None


# ------------------------------------------------------------------------------------------- conversión


def _territorio(t: TerritorioResumen) -> TerritorioSalida:
    return TerritorioSalida(cvegeo=t.cvegeo, nombre=t.nombre, nivel=t.nivel, padre=t.padre)


def _territorio_detalle(t: TerritorioDetalle) -> TerritorioDetalleSalida:
    return TerritorioDetalleSalida(
        cvegeo=t.cvegeo,
        nombre=t.nombre,
        nivel=t.nivel,
        padre=t.padre,
        area_km2=_texto(t.area_km2),
        cabecera=t.cabecera,
        localidades=t.localidades,
    )


def _indicador(i: IndicadorLeido) -> IndicadorSalida:
    return IndicadorSalida(
        clave=i.clave,
        nombre=i.nombre,
        definicion=i.definicion,
        unidad=i.unidad,
        denominador=i.denominador,
        sentido=i.sentido,
    )


def _cifra(
    i: IndicadorLeido, c: CifraLeida, nombres: dict[str, str], distribucion: list[Decimal] | None = None
) -> CifraSalida:
    return CifraSalida(
        dato_id=c.valor_id,
        distribucion=[v for v in (_texto(x) for x in distribucion or []) if v is not None],
        indicador=_indicador(i),
        periodo=c.periodo,
        valor=_texto(c.valor),
        cv=_texto(c.cv),
        limite_inferior=_texto(c.limite_inferior),
        limite_superior=_texto(c.limite_superior),
        marcas=[MarcaSalida(clave=m, nombre=nombres.get(m, m)) for m in c.marcas],
        valor_estatal=_texto(c.valor_estatal),
        diferencia_estatal=_texto(c.diferencia_estatal),
        lugar_estatal=c.lugar_estatal,
        total_lugares=c.total_lugares,
        periodo_anterior=c.periodo_anterior,
        valor_anterior=_texto(c.valor_anterior),
        cambio=_texto(c.cambio),
        fuente=c.fuente,
        fecha_corte=c.fecha_corte,
        metodologia_version=c.metodologia_version,
        nota_metodologia=c.metodologia_nota,
    )


# ------------------------------------------------------------------------------------------------- rutas


@router.get("/territorios", response=list[TerritorioSalida], summary="Buscar entidad o municipio")
def buscar_territorios(request: HttpRequest, q: str = Query("", max_length=200)) -> list[TerritorioSalida]:
    return [_territorio(t) for t in consultas.buscar_territorios(q, LectorLecturaOrm())]


@router.get(
    "/indicadores",
    response=list[AmbitoMenuSalida],
    summary="Ámbitos, temas e indicadores en el orden de la campaña activa",
)
def indicadores(request: HttpRequest) -> list[AmbitoMenuSalida]:
    return [
        AmbitoMenuSalida(
            clave=a.ambito.clave,
            nombre=a.ambito.nombre,
            es_contexto=a.ambito.es_contexto,
            temas=[
                TemaMenuSalida(
                    clave=t.clave,
                    nombre=t.nombre,
                    indicadores=[
                        IndicadorMenuSalida(
                            **_indicador(i.indicador).model_dump(),
                            con_datos=i.indicador.con_datos,
                            en_mapa=i.en_mapa,
                            por_defecto=i.por_defecto,
                        )
                        for i in t.indicadores
                    ],
                )
                for t in a.temas
            ],
        )
        for a in consultas.catalogo_de_indicadores(_campana(request), LectorLecturaOrm())
    ]


@router.get(
    "/mapa/municipios",
    response={200: MapaSalida, **NO_ENCONTRADO},
    summary="Mapa municipal de un indicador (GeoJSON en EPSG:4326, periodo más reciente)",
)
def mapa_municipios(
    request: HttpRequest,
    indicador: str = Query(..., max_length=200),
    detalle: int = Query(1, ge=1, le=2, description="1 = vista estatal, 2 = acercamiento"),
) -> MapaSalida:
    try:
        mapa = consultas.mapa_municipal(indicador, detalle, LectorLecturaOrm())
    except NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    return MapaSalida(
        features=[
            FeatureMunicipio(
                id=m.cvegeo,
                geometry=json.loads(m.geojson),
                properties=PropiedadesMunicipio(
                    cvegeo=m.cvegeo,
                    nombre=m.nombre,
                    valor=_texto(m.cifra.valor) if m.cifra else None,
                    clase=m.clase,
                    lugar_estatal=m.cifra.lugar_estatal if m.cifra else None,
                    total_lugares=m.cifra.total_lugares if m.cifra else None,
                    marcas=list(m.cifra.marcas) if m.cifra else [],
                    dato_id=m.cifra.valor_id if m.cifra else None,
                ),
            )
            for m in mapa.municipios
        ],
        metadatos=MetadatosMapa(
            indicador=_indicador(mapa.indicador),
            periodo=mapa.periodo,
            fuente=mapa.fuente,
            fecha_corte=mapa.fecha_corte,
            fecha_publicacion=mapa.fecha_publicacion,
            valor_estatal=_texto(mapa.valor_estatal),
            metodologia_version=mapa.metodologia_version,
            nota_metodologia=mapa.metodologia_nota,
            leyenda=LeyendaSalida(
                minimo=_texto(mapa.leyenda.minimo),
                cortes=[c for c in (_texto(c) for c in mapa.leyenda.cortes) if c is not None],
            ),
            marcas=[MarcaSalida(clave=c, nombre=n) for c, n in mapa.marcas.items()],
        ),
    )


def _coleccion(geometrias: list[GeometriaLeida]) -> ColeccionTerritorios:
    return ColeccionTerritorios(
        features=[
            FeatureTerritorio(
                id=g.cvegeo,
                geometry=json.loads(g.geojson),
                properties=PropiedadesTerritorio(cvegeo=g.cvegeo, nombre=g.nombre),
            )
            for g in geometrias
        ]
    )


@router.get(
    "/mapa/contorno",
    response=ContornoSalida,
    summary="Contorno de las entidades y de sus municipios, sin indicador (GeoJSON en EPSG:4326)",
)
def mapa_contorno(
    request: HttpRequest,
    detalle: int = Query(1, ge=1, le=2, description="1 = vista estatal, 2 = acercamiento"),
) -> ContornoSalida:
    contorno = consultas.contorno_territorial(detalle, LectorLecturaOrm())
    return ContornoSalida(
        entidades=_coleccion(contorno.entidades), municipios=_coleccion(contorno.municipios)
    )


@router.get(
    "/ficha/{cvegeo}",
    response={200: FichaSalida, **NO_ENCONTRADO},
    summary="Ficha de la entidad o de un municipio por ámbitos, con el contexto estatal de cada cifra",
)
def ficha(request: HttpRequest, cvegeo: str) -> FichaSalida:
    try:
        resultado = consultas.ficha(cvegeo, _campana(request), LectorLecturaOrm(), sin_dato=leer_sin_dato())
    except NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    return FichaSalida(
        territorio=_territorio_detalle(resultado.territorio),
        ambitos=[
            AmbitoFichaSalida(
                clave=a.ambito.clave,
                nombre=a.ambito.nombre,
                es_contexto=a.ambito.es_contexto,
                temas=[
                    TemaFichaSalida(
                        clave=t.clave,
                        nombre=t.nombre,
                        cifras=[
                            _cifra(
                                c.indicador,
                                c.cifra,
                                resultado.marcas,
                                resultado.distribuciones.get(c.indicador.clave),
                            )
                            for c in t.cifras
                        ],
                    )
                    for t in a.temas
                ],
                sin_dato=[
                    SinDatoSalida(
                        indicador=s.indicador,
                        nombre=s.nombre,
                        motivo=s.motivo,
                        presentacion=s.presentacion,
                    )
                    for s in a.sin_dato
                ],
            )
            for a in resultado.ambitos
        ],
    )


@router.get(
    "/dato/{dato_id}",
    response={200: DatoSalida, **NO_ENCONTRADO},
    summary="De dónde sale una cifra: fuente, licencia, archivo, huella y fechas (RT-02)",
)
def dato(request: HttpRequest, dato_id: int) -> DatoSalida:
    try:
        resultado = consultas.dato(dato_id, LectorLecturaOrm(), LectorConfigurado())
    except NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    linaje = resultado.linaje
    return DatoSalida(
        cifra=_cifra(resultado.indicador, resultado.cifra, resultado.marcas),
        territorio=_territorio_detalle(resultado.territorio),
        metodologia=MetodologiaSalida(
            version=resultado.cifra.metodologia_version, nota=resultado.cifra.metodologia_nota
        ),
        fuente=None
        if linaje is None
        else FuenteSalida(
            clave=linaje.fuente_clave,
            institucion=linaje.institucion,
            siglas=linaje.siglas,
            licencia=linaje.licencia,
            atribucion=linaje.atribucion,
        ),
        archivo=None
        if linaje is None
        else ArchivoSalida(
            conjunto=linaje.conjunto,
            nombre_original=linaje.nombre_original,
            sha256=linaje.sha256,
            bytes=linaje.bytes,
            mecanismo=linaje.mecanismo,
            fecha_publicacion=linaje.fecha_publicacion,
            fecha_corte=linaje.fecha_corte,
            fecha_obtencion=linaje.fecha_obtencion,
        ),
    )
