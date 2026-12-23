"""Rutas del tablero de Panorama (dic 2026): un indicador en todos los municipios y la evolución.

Públicas dentro de la sesión (datos oficiales agregados, sin campaña). Las cifras salen como texto decimal
exacto.
"""

from datetime import date
from decimal import Decimal

from django.http import HttpRequest
from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from veta.territorial.aplicacion import tablero
from veta.territorial.aplicacion.consultas_lectura import NoEncontrado
from veta.territorial.puertos.lectura import IndicadorLeido

from ..orm.consultas_lectura import LectorLecturaOrm

router = Router(tags=["territorial"])


def _texto(valor: Decimal | None) -> str | None:
    """Decimal exacto como texto, sin ceros de relleno ni notación científica."""
    if valor is None:
        return None
    normalizado = valor.normalize()
    return format(normalizado if normalizado != 0 else Decimal(0), "f")


class IndicadorTableroSalida(Schema):
    clave: str
    nombre: str
    unidad: str
    ambito: str
    tema: str
    tema_nombre: str


class PuntoTableroSalida(Schema):
    periodo: str
    valor: str | None
    valor_estatal: str | None


class SerieTableroSalida(Schema):
    metodologia_version: str | None
    puntos: list[PuntoTableroSalida]
    periodos_omitidos: int = Field(description="Periodos con otra metodología, que no se unen a la serie")


class MunicipioTableroSalida(Schema):
    cvegeo: str
    nombre: str
    valor: str | None
    lugar_estatal: int | None
    total_lugares: int | None
    cv: str | None
    marcas: list[str]
    serie: SerieTableroSalida | None


class IndicadorPorMunicipiosSalida(Schema):
    indicador: IndicadorTableroSalida
    periodo: str | None
    valor_estatal: str | None
    fuente: str | None
    fecha_corte: date | None
    metodologia_version: str | None
    marcas: dict[str, str] = Field(description="Nombre de cada marca de calidad presente")
    serie_estatal: SerieTableroSalida | None
    municipios: list[MunicipioTableroSalida]


class SerieIndicadorSalida(Schema):
    indicador: IndicadorTableroSalida
    fuente: str | None
    fecha_corte: date | None
    serie: SerieTableroSalida


def _indicador(i: IndicadorLeido) -> IndicadorTableroSalida:
    return IndicadorTableroSalida(
        clave=i.clave,
        nombre=i.nombre,
        unidad=i.unidad,
        ambito=i.ambito,
        tema=i.tema,
        tema_nombre=i.tema_nombre,
    )


def _serie(s: tablero.Serie | None) -> SerieTableroSalida | None:
    if s is None:
        return None
    return SerieTableroSalida(
        metodologia_version=s.metodologia_version,
        puntos=[
            PuntoTableroSalida(
                periodo=p.periodo, valor=_texto(p.valor), valor_estatal=_texto(p.valor_estatal)
            )
            for p in s.puntos
        ],
        periodos_omitidos=s.periodos_omitidos,
    )


class MunicipioListaTableroSalida(Schema):
    cvegeo: str
    nombre: str


@router.get(
    "/tablero/municipios",
    response=list[MunicipioListaTableroSalida],
    summary="Los municipios de la entidad con su clave, para los selectores del tablero",
)
def municipios(request: HttpRequest) -> list[MunicipioListaTableroSalida]:
    return [
        MunicipioListaTableroSalida(cvegeo=t.cvegeo, nombre=t.nombre)
        for t in tablero.municipios(LectorLecturaOrm())
    ]


@router.get(
    "/tablero/indicadores",
    response=list[str],
    summary="Claves de los indicadores con cifra municipal (los que el tablero ofrece)",
)
def indicadores_municipales(request: HttpRequest) -> list[str]:
    return tablero.indicadores_municipales(LectorLecturaOrm())


@router.get(
    "/tablero/indicador/{clave}",
    response={200: IndicadorPorMunicipiosSalida, 404: dict[str, str]},
    summary="Un indicador en todos los municipios (cifra vigente y, si se pide, su evolución), sin geometría",
)
def indicador_por_municipios(
    request: HttpRequest,
    clave: str,
    series: bool = Query(False, description="Agregar la evolución de cada municipio y del estado"),
) -> IndicadorPorMunicipiosSalida:
    try:
        r = tablero.indicador_por_municipios(clave, LectorLecturaOrm(), con_series=series)
    except NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    return IndicadorPorMunicipiosSalida(
        indicador=_indicador(r.indicador),
        periodo=r.periodo,
        valor_estatal=_texto(r.valor_estatal),
        fuente=r.fuente,
        fecha_corte=r.fecha_corte,
        metodologia_version=r.metodologia_version,
        marcas=r.marcas,
        serie_estatal=_serie(r.serie_estatal),
        municipios=[
            MunicipioTableroSalida(
                cvegeo=m.cvegeo,
                nombre=m.nombre,
                valor=_texto(m.cifra.valor) if m.cifra else None,
                lugar_estatal=m.cifra.lugar_estatal if m.cifra else None,
                total_lugares=m.cifra.total_lugares if m.cifra else None,
                cv=_texto(m.cifra.cv) if m.cifra else None,
                marcas=list(m.cifra.marcas) if m.cifra else [],
                serie=_serie(m.serie),
            )
            for m in r.municipios
        ],
    )


@router.get(
    "/tablero/series/{cvegeo}",
    response={200: list[SerieIndicadorSalida], 400: dict[str, str], 404: dict[str, str]},
    summary="Evolución de hasta 12 indicadores en un territorio, con el valor estatal de cada periodo",
)
def series_de_territorio(
    request: HttpRequest,
    cvegeo: str,
    indicadores: str = Query(..., description="Claves separadas por comas, hasta 12"),
) -> list[SerieIndicadorSalida]:
    claves = [c.strip() for c in indicadores.split(",") if c.strip()]
    try:
        series = tablero.series_de_territorio(cvegeo, claves, LectorLecturaOrm())
    except NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    except ValueError as error:
        raise HttpError(400, str(error)) from error
    return [
        SerieIndicadorSalida(
            indicador=_indicador(s.indicador),
            fuente=s.fuente,
            fecha_corte=s.fecha_corte,
            serie=_serie(s.serie)
            or SerieTableroSalida(metodologia_version=None, puntos=[], periodos_omitidos=0),
        )
        for s in series
    ]
