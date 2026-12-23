"""Rutas por campaña de E4 (RF-G-04, RF-M1-07, RF-M1-13): segmentos, prioridad y escenarios de alianza.

Leen y escriben solo la campaña activa de la sesión (seguridad por fila, RT-05); sin campaña activa responden
403. Porcentajes de 0 a 1 y votos como texto decimal exacto; el margen, en puntos. Toda fila trae `estimado`
(viene de 2021 por sección, ADR-027) e `incompleto` (le faltó una elección de referencia, decisión F) para que
la pantalla muestre la marca junto al dato. Describen patrones agregados: no son pronóstico ni encuesta
(R10, R11).
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from django.db import transaction
from django.http import HttpRequest
from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from veta.plataforma.aplicacion import configuracion
from veta.territorial.aplicacion.escenarios_campana import (
    EscenarioInvalido,
    NuevoEscenario,
    guardar_escenario,
)

from ..orm.consultas_electorales import LectorElectoralOrm
from ..orm.lectura_campana import EscenarioAlianza, EscenarioResultado, PrioridadMunicipio, SegmentoTerritorio
from ..orm.repositorio_recalculo import RepositorioRecalculoOrm
from .territorio import _campana, _texto

router = Router(tags=["campaña"])

LEYENDA = "Describe patrones de resultados publicados: no es pronóstico ni encuesta."
LEYENDA_ESCENARIO = "Escenario: no es pronóstico ni encuesta."
BASE_VOTOS = "Votos perdidos, brecha para ganar y abstención están calculados sobre la lista nominal."
SUPUESTO_ALIANZA = (
    "La alianza de hoy se aplica a las elecciones pasadas con el reparto de las combinaciones de la campaña "
    "(ADR-017); los rivales se agrupan según las coaliciones vigentes del catálogo."
)
SIN_CAMPANA = {403: dict[str, str]}


def _activa(request: HttpRequest) -> int:
    campana = _campana(request)
    if campana is None:
        raise HttpError(403, "Elige una campaña activa para ver sus cálculos")
    return campana


def _nombres() -> dict[str, str]:
    return LectorElectoralOrm().nombres_municipios()


# ---------------------------------------------------------------------------------------------- segmentos


class SegmentoSalida(Schema):
    nivel: str
    clave: str
    nombre: str
    municipio: str | None
    segmento: str
    porcentaje_actual: str
    mejor_porcentaje_historico: str
    primer_rival: str | None
    porcentaje_primer_rival: str
    margen: str = Field(description="Puntos porcentuales: la campaña menos el primer rival")
    votos_perdidos: str | None
    brecha_para_ganar: str | None
    abstencion: str | None
    participacion: str | None
    lista_nominal: int | None
    rivales: dict[str, str] = Field(description="Porcentaje de cada bloque rival")
    estimado: bool
    incompleto: bool
    elecciones_usadas: int


class SegmentosSalida(Schema):
    parametros_id: int | None
    nivel: str
    leyenda: str
    base_votos: str
    supuestos: list[str]
    filas: list[SegmentoSalida]


@router.get(
    "/electoral/segmentos",
    response={200: SegmentosSalida, **SIN_CAMPANA},
    summary="Segmentos de la campaña por municipio o por sección (D-25)",
)
def segmentos(
    request: HttpRequest,
    nivel: Literal["municipio", "seccion"] = "municipio",
    municipio: str | None = Query(None, pattern=r"^\d{5}$"),
) -> SegmentosSalida:
    campana = _activa(request)
    consulta = SegmentoTerritorio.objects.filter(campana_id=campana, nivel=nivel)
    if municipio:
        consulta = (
            consulta.filter(municipio=municipio) if nivel == "seccion" else consulta.filter(clave=municipio)
        )
    nombres = _nombres()
    filas = [
        SegmentoSalida(
            nivel=s.nivel,
            clave=s.clave,
            nombre=nombres.get(s.clave, s.clave) if s.nivel == "municipio" else f"Sección {s.clave}",
            municipio=s.municipio,
            segmento=s.segmento,
            porcentaje_actual=_texto(s.porcentaje_actual) or "0",
            mejor_porcentaje_historico=_texto(s.mejor_porcentaje_historico) or "0",
            primer_rival=s.primer_rival,
            porcentaje_primer_rival=_texto(s.porcentaje_primer_rival) or "0",
            margen=_texto(s.margen) or "0",
            votos_perdidos=_texto(s.votos_perdidos),
            brecha_para_ganar=_texto(s.brecha_para_ganar),
            abstencion=_texto(s.abstencion),
            participacion=_texto(s.participacion),
            lista_nominal=s.lista_nominal,
            rivales={k: _texto(Decimal(v)) or "0" for k, v in s.rivales.items()},
            estimado=s.estimado,
            incompleto=s.incompleto,
            elecciones_usadas=s.elecciones_usadas,
        )
        for s in consulta.order_by("clave")
    ]
    return SegmentosSalida(
        parametros_id=configuracion.vigentes(campana).id,
        nivel=nivel,
        leyenda=LEYENDA,
        base_votos=BASE_VOTOS,
        supuestos=[SUPUESTO_ALIANZA],
        filas=filas,
    )


# ---------------------------------------------------------------------------------------------- prioridad


class PrioridadSalida(Schema):
    cvegeo: str
    nombre: str
    indice: str | None = Field(description="0 a 100; vacío si falta un componente")
    faltantes: list[str]
    segmento: str | None
    oportunidad: str | None
    peso_electoral: str | None
    necesidad: str | None
    necesidad_marcada: bool = Field(description="Falta más de la mitad de los indicadores de necesidad")
    deficit_atencion: str | None
    quejas: str | None = Field(description="Quejas publicadas (E11): componente con peso 0 por omisión")
    quejas_documentos: int = Field(description="Documentos con quejas publicadas en el periodo de la demanda")
    clasificacion_cobertura: str | None
    afinidad_tematica: str | None
    debilidad: bool | None
    temas_afinidad: list[str]
    temas_cubiertos: list[str]
    estimado: bool
    incompleto: bool


class BaseCoberturaSalida(Schema):
    documentos: int
    minimo: int
    suficiente: bool
    periodo_inicio: date
    periodo_fin: date
    aviso: str | None


class PrioridadesSalida(Schema):
    parametros_id: int | None
    pesos: dict[str, str]
    leyenda: str
    cobertura: BaseCoberturaSalida | None
    filas: list[PrioridadSalida]


def _base(p: PrioridadMunicipio | None) -> BaseCoberturaSalida | None:
    if p is None or p.cobertura_documentos is None or p.cobertura_periodo_inicio is None:
        return None
    suficiente = bool(p.cobertura_base_suficiente)
    return BaseCoberturaSalida(
        documentos=p.cobertura_documentos,
        minimo=p.cobertura_minimo or 0,
        suficiente=suficiente,
        periodo_inicio=p.cobertura_periodo_inicio,
        periodo_fin=p.cobertura_periodo_fin or p.cobertura_periodo_inicio,
        aviso=None
        if suficiente
        else (
            f"El déficit de atención se calculó con {p.cobertura_documentos} documentos, menos que el mínimo "
            f"de {p.cobertura_minimo}: con pocos datos casi todos los municipios salen como ignorados."
        ),
    )


@router.get(
    "/prioridad",
    response={200: PrioridadesSalida, **SIN_CAMPANA},
    summary="Índice de prioridad por municipio con sus componentes y la afinidad temática",
)
def prioridad(request: HttpRequest) -> PrioridadesSalida:
    campana = _activa(request)
    version = configuracion.vigentes(campana)
    filas = list(PrioridadMunicipio.objects.filter(campana_id=campana))
    filas.sort(key=lambda p: (p.indice is None, -(p.indice or 0), p.cvegeo))
    nombres = _nombres()
    p = version.parametros
    return PrioridadesSalida(
        parametros_id=version.id,
        pesos={
            "oportunidad": _texto(p.peso_oportunidad) or "0",
            "peso_electoral": _texto(p.peso_electoral) or "0",
            "necesidad": _texto(p.peso_necesidad) or "0",
            "deficit_atencion": _texto(p.peso_atencion) or "0",
            "quejas": _texto(p.peso_quejas) or "0",
        },
        leyenda=LEYENDA,
        cobertura=_base(filas[0] if filas else None),
        filas=[
            PrioridadSalida(
                cvegeo=f.cvegeo,
                nombre=nombres.get(f.cvegeo, f.cvegeo),
                indice=_texto(f.indice),
                faltantes=list(f.faltantes),
                segmento=f.segmento,
                oportunidad=_texto(f.oportunidad),
                peso_electoral=_texto(f.peso_electoral),
                necesidad=_texto(f.necesidad),
                necesidad_marcada=f.necesidad_marcada,
                deficit_atencion=_texto(f.deficit_atencion),
                quejas=_texto(f.quejas),
                quejas_documentos=f.quejas_documentos,
                clasificacion_cobertura=f.clasificacion_cobertura,
                afinidad_tematica=_texto(f.afinidad_tematica),
                debilidad=f.debilidad,
                temas_afinidad=list(f.temas_afinidad),
                temas_cubiertos=list(f.temas_cubiertos),
                estimado=f.estimado,
                incompleto=f.incompleto,
            )
            for f in filas
        ],
    )


# ---------------------------------------------------------------------------------------------- escenarios

Transferencia = Annotated[Decimal, Field(ge=0, le=100, max_digits=6, decimal_places=3)]


class EscenarioEntrada(Schema):
    nombre: str = Field(min_length=1, max_length=120)
    eleccion_id: int = Field(gt=0)
    partidos: list[str] = Field(min_length=1, max_length=30)
    transferencias: dict[str, Transferencia] = Field(
        default_factory=dict,
        description="Porcentaje (0 a 100) del voto de cada partido que se suma; sin dato = 100",
    )
    reparto: Literal["proporcional", "iguales"] | None = None
    supuestos: str = Field("", max_length=2000)


class EscenarioSalida(Schema):
    id: int
    nombre: str
    eleccion_id: int
    partidos: list[str]
    transferencias: dict[str, str]
    reparto: str
    supuestos: str
    rivales_usados: list[str]
    parametros_id: int | None


class MarcadorSalida(Schema):
    gana: int
    no_gana: int = Field(description="Pierde o empata")


class FilaEscenarioSalida(Schema):
    nivel: str
    clave: str
    nombre: str
    votos_combinacion: str
    primer_rival: str | None
    votos_primer_rival: str
    gana: bool
    margen_votos: str
    estimado: bool


class ResultadoEscenarioSalida(Schema):
    escenario: EscenarioSalida
    leyenda: str
    nivel: str
    marcador: MarcadorSalida
    filas: list[FilaEscenarioSalida]


def _escenario(e: EscenarioAlianza) -> EscenarioSalida:
    return EscenarioSalida(
        id=e.pk,
        nombre=e.nombre,
        eleccion_id=e.eleccion_base_id,
        partidos=list(e.partidos),
        transferencias={k: _texto(Decimal(v)) or "0" for k, v in e.transferencias.items()},
        reparto=e.reparto,
        supuestos=e.supuestos,
        rivales_usados=list(e.rivales_usados),
        parametros_id=e.parametros_id,
    )


@router.get(
    "/escenarios",
    response={200: list[EscenarioSalida], **SIN_CAMPANA},
    summary="Escenarios de alianza guardados",
)
def escenarios(request: HttpRequest) -> list[EscenarioSalida]:
    campana = _activa(request)
    return [_escenario(e) for e in EscenarioAlianza.objects.filter(campana_id=campana).order_by("nombre")]


@router.post(
    "/escenarios",
    response={201: EscenarioSalida, 422: dict[str, str], **SIN_CAMPANA},
    summary="Guarda un escenario de alianza y calcula su resultado",
)
def guardar(request: HttpRequest, datos: EscenarioEntrada) -> tuple[int, EscenarioSalida]:
    campana = _activa(request)
    try:
        with transaction.atomic():
            nuevo = guardar_escenario(
                campana,
                NuevoEscenario(
                    nombre=datos.nombre,
                    eleccion_id=datos.eleccion_id,
                    partidos=datos.partidos,
                    transferencias=datos.transferencias,
                    reparto=datos.reparto,
                    supuestos=datos.supuestos,
                ),
                usuario_id=request.user.pk,
                repo=RepositorioRecalculoOrm(),
            )
    except EscenarioInvalido as error:
        raise HttpError(422, str(error)) from error
    return 201, _escenario(EscenarioAlianza.objects.get(pk=nuevo))


@router.get(
    "/escenarios/{escenario_id}/resultado",
    response={200: ResultadoEscenarioSalida, 404: dict[str, str], **SIN_CAMPANA},
    summary="Resultado de un escenario por municipio, sección o estado",
)
def resultado_escenario(
    request: HttpRequest,
    escenario_id: int,
    nivel: Literal["estado", "municipio", "seccion"] = "municipio",
) -> ResultadoEscenarioSalida:
    campana = _activa(request)
    escenario = EscenarioAlianza.objects.filter(campana_id=campana, pk=escenario_id).first()
    if escenario is None:
        raise HttpError(404, f"No existe el escenario {escenario_id} en la campaña activa")
    nombres = _nombres()
    filas = list(EscenarioResultado.objects.filter(escenario=escenario, nivel=nivel).order_by("clave"))
    gana = sum(1 for f in filas if f.gana)

    def nombre(f: EscenarioResultado) -> str:
        if f.nivel == "seccion":
            return f"Sección {f.clave}"
        return nombres.get(f.clave, "Estado" if f.nivel == "estado" else f.clave)

    return ResultadoEscenarioSalida(
        escenario=_escenario(escenario),
        leyenda=LEYENDA_ESCENARIO,
        nivel=nivel,
        marcador=MarcadorSalida(gana=gana, no_gana=len(filas) - gana),
        filas=[
            FilaEscenarioSalida(
                nivel=f.nivel,
                clave=f.clave,
                nombre=nombre(f),
                votos_combinacion=_texto(f.votos_combinacion) or "0",
                primer_rival=f.primer_rival,
                votos_primer_rival=_texto(f.votos_primer_rival) or "0",
                gana=f.gana,
                margen_votos=_texto(f.margen_votos) or "0",
                estimado=f.estimado,
            )
            for f in filas
        ],
    )
