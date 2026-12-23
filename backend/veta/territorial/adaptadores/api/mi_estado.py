"""Rutas de «Mi estado» para la SPA (UI-15; RF-M1-15; ADR-043).

`GET /api/estado/indice` trae la estructura de la pantalla (temas, subtemas y tarjetas con su tamaño, sin
series), la población de la portada y la cifra titular de cada tema. `GET /api/estado/secciones/{clave}` trae
un tema con las series de todas sus tarjetas y periodos: una petición por tema, y cambiar de año no pide nada.

Son datos públicos: la respuesta no depende de la campaña activa, salvo para saber de qué entidad se trata.
Las cifras viajan como texto decimal exacto; un dato que falta es `null`, nunca cero. Cada respuesta lleva un
`ETag` calculado de su contenido y `Cache-Control: private, max-age=300`; con `If-None-Match` igual, 304.
(El archivo se llama `mi_estado` porque `estado` ya es el router de gira.)
"""

import hashlib
from datetime import date
from typing import Any, Literal

from django.http import HttpRequest, HttpResponse
from ninja import Path, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from veta.territorial.aplicacion import consultas_estado as consultas
from veta.territorial.aplicacion.consultas_estado import Titular
from veta.territorial.dominio.estado import Grafica
from veta.territorial.puertos.estado import EntidadLeida, LecturaVisible, TarjetaLeida

from ..orm.consultas_estado import LectorEstadoOrm
from .territorio import NO_ENCONTRADO, _campana, _texto

router = Router(tags=["mi estado"])
CACHE = "private, max-age=300"
SIN_CAMBIOS: dict[int, Any] = {304: None}

Tipo = Literal[
    "barras_h",
    "barras_h_apiladas",
    "barras",
    "apiladas",
    "apiladas_100",
    "lineas",
    "areas",
    "multiples",
    "piramide",
    "dona",
    "medidor",
    "cuadricula",
    "segmentos",
]


class EstadoEntidadSalida(Schema):
    cvegeo: str
    nombre: str
    municipios: int


class EstadoTitularSalida(Schema):
    indicador: str
    etiqueta: str
    valor: str
    unidad: str
    periodo: str
    fuente: str | None
    fecha_corte: date | None
    dato_id: int
    marcas: list[str]
    es_reserva: bool = Field(
        description="Suple a la cifra titular del tema mientras su fuente no esté cargada"
    )
    referencia: str | None = Field(
        default=None, description="La cifra nacional del mismo periodo, si la fuente la publica"
    )


class EstadoTarjetaBase(Schema):
    clave: str
    subtema: str
    titulo: str
    subtitulo: str
    tipo: Tipo
    eje: Literal["categoria", "periodo"]
    color: Literal["tema", "concepto", "categorias", "ordinal", "sexo"]
    unidad: str
    ancho: int = Field(description="Columnas que ocupa en la rejilla de 12")
    alto_px: int | None = Field(description="Alto reservado del lienzo; vacío si lo da el contenido")
    nota: str | None
    nivel: Literal["estado", "municipio"] = Field(
        description="«estado»: solo representativa por entidad; «municipio»: existe el dato municipal"
    )
    mapa_indicador: str | None = Field(
        default=None, description="Indicador que abre «Ver en el mapa» (/territorial?indicador=…)"
    )


class EstadoLecturaSalida(Schema):
    """Una oración revisada por el operador (E13, sesión 6). La que no está revisada no viaja."""

    periodo: str = Field(
        description="De qué periodo habla («2025»; en un resumen, varios separados por «; »)"
    )
    texto: str
    cifra: str | None = Field(default=None, description="La cifra clave (solo en la lectura de una tarjeta)")
    cifra_texto: str | None = Field(default=None, description="La cifra clave como se lee («74 %»)")
    etiqueta: str | None = Field(default=None, description="De qué es la cifra clave")


class EstadoTarjetaIndiceSalida(EstadoTarjetaBase):
    con_datos: bool
    motivo_sin_dato: str | None = Field(description="Solo si no hay datos: por qué todavía no los hay")
    con_lectura: bool = Field(
        default=False,
        description="Su sección trae cifra clave y lectura revisadas: el esqueleto reserva su lugar",
    )


class EstadoSubtemaSalida(Schema):
    clave: str
    titulo: str
    descripcion: str | None
    icono: str
    tarjetas: list[EstadoTarjetaIndiceSalida]


class EstadoTemaSalida(Schema):
    clave: str
    titulo: str
    icono: str
    ambito: str | None
    titular: EstadoTitularSalida | None
    subtemas: list[EstadoSubtemaSalida]
    resumen: EstadoLecturaSalida | None = Field(default=None, description="Solo si el operador lo revisó")


class EstadoIndiceSalida(Schema):
    entidad: EstadoEntidadSalida
    indicador_poblacion: str = Field(description="Indicador de la portada y del minimapa")
    poblacion: EstadoTitularSalida | None
    temas: list[EstadoTemaSalida]


class EstadoSerieSalida(Schema):
    nombre: str
    datos: list[str | None] = Field(description="Un valor por categoría; null = sin dato (nunca cero)")
    dato_ids: list[int | None] = Field(description="Para abrir «de dónde sale este dato» (/api/dato/{id})")
    referencia: list[str | None] = Field(
        default_factory=list,
        description="La cifra nacional de cada dato (misma posición); vacía si la fuente no la publica",
    )


class EstadoVarianteSalida(Schema):
    periodo: str | None = Field(description="Vacío cuando las categorías ya son los periodos")
    series: list[EstadoSerieSalida]


class EstadoTarjetaSalida(EstadoTarjetaBase):
    centro: Literal["mayor", "total"] | None
    maximo: str | None
    categorias: list[str]
    variantes: list[EstadoVarianteSalida] = Field(
        description="La más reciente primero; vacía si no hay datos"
    )
    marcas: list[str]
    notas_de_serie: list[str] = Field(
        description=(
            "Avisos de ruptura de serie, de periodos omitidos y de los periodos con cifras preliminares"
        )
    )
    fuentes: list[str]
    fecha_corte: date | None
    motivo_sin_dato: str | None = Field(
        description="Solo si no hay datos: por qué («En espera de su fuente»)"
    )
    lectura: EstadoLecturaSalida | None = Field(
        default=None, description="Cifra clave y lectura junto a la gráfica, solo si el operador la revisó"
    )


class EstadoSeccionSalida(Schema):
    clave: str
    titulo: str
    entidad: EstadoEntidadSalida
    tarjetas: list[EstadoTarjetaSalida]


def _entidad(e: EntidadLeida) -> EstadoEntidadSalida:
    return EstadoEntidadSalida(cvegeo=e.cvegeo, nombre=e.nombre, municipios=e.municipios)


def _titular(t: Titular | None) -> EstadoTitularSalida | None:
    if t is None:
        return None
    return EstadoTitularSalida(
        indicador=t.indicador,
        etiqueta=t.etiqueta,
        valor=_texto(t.valor) or "0",
        unidad=t.unidad,
        periodo=t.periodo,
        fuente=t.fuente,
        fecha_corte=t.fecha_corte,
        dato_id=t.dato_id,
        marcas=list(t.marcas),
        es_reserva=t.es_reserva,
        referencia=_texto(t.referencia),
    )


def _base(t: TarjetaLeida, alto_px: int | None) -> dict[str, Any]:
    return {
        "clave": t.clave,
        "subtema": t.subtema,
        "titulo": t.titulo,
        "subtitulo": t.subtitulo,
        "tipo": t.tipo,
        "eje": t.eje,
        "color": t.color,
        "unidad": t.unidad,
        "ancho": t.ancho,
        "alto_px": alto_px,
        "nivel": t.nivel,
        "nota": t.nota,
        "mapa_indicador": t.mapa_indicador,
    }


def _lectura(lectura: LecturaVisible | None) -> EstadoLecturaSalida | None:
    if lectura is None:
        return None
    return EstadoLecturaSalida(
        periodo=lectura.periodo,
        texto=lectura.texto,
        cifra=_texto(lectura.cifra),
        cifra_texto=lectura.cifra_texto,
        etiqueta=lectura.etiqueta,
    )


def _variantes(g: Grafica) -> list[EstadoVarianteSalida]:
    return [
        EstadoVarianteSalida(
            periodo=v.periodo,
            series=[
                EstadoSerieSalida(
                    nombre=s.nombre,
                    datos=[_texto(d) for d in s.datos],
                    dato_ids=list(s.dato_ids),
                    referencia=[_texto(r) for r in s.referencia],
                )
                for s in v.series
            ],
        )
        for v in g.variantes
    ]


def _responder(request: HttpRequest, salida: Schema) -> HttpResponse:
    """JSON con `ETag` del contenido; 304 si el navegador ya tiene esa misma versión."""
    cuerpo = salida.model_dump_json().encode()
    etag = '"' + hashlib.sha256(cuerpo).hexdigest()[:32] + '"'
    if request.headers.get("If-None-Match") == etag:
        respuesta = HttpResponse(status=304)
    else:
        respuesta = HttpResponse(cuerpo, content_type="application/json")
    respuesta["ETag"] = etag
    respuesta["Cache-Control"] = CACHE
    return respuesta


@router.get(
    "/estado/indice",
    response={200: EstadoIndiceSalida, **SIN_CAMBIOS, **NO_ENCONTRADO},
    summary="Mi estado: estructura de la pantalla, población y cifra titular de cada tema",
)
def indice(request: HttpRequest) -> HttpResponse:
    try:
        i = consultas.indice(_campana(request), LectorEstadoOrm())
    except consultas.NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    salida = EstadoIndiceSalida(
        entidad=_entidad(i.entidad),
        indicador_poblacion=consultas.INDICADOR_POBLACION,
        poblacion=_titular(i.poblacion),
        temas=[
            EstadoTemaSalida(
                clave=t.tema.clave,
                titulo=t.tema.titulo,
                icono=t.tema.icono,
                ambito=t.tema.ambito,
                titular=_titular(t.titular),
                resumen=_lectura(t.resumen),
                subtemas=[
                    EstadoSubtemaSalida(
                        clave=st.tema.clave,
                        titulo=st.tema.titulo,
                        descripcion=st.tema.descripcion,
                        icono=st.tema.icono,
                        tarjetas=[
                            EstadoTarjetaIndiceSalida(
                                **_base(tj.tarjeta, tj.alto_px),
                                con_datos=tj.con_datos,
                                motivo_sin_dato=tj.motivo_sin_dato,
                                con_lectura=tj.con_lectura,
                            )
                            for tj in st.tarjetas
                        ],
                    )
                    for st in t.subtemas
                ],
            )
            for t in i.temas
        ],
    )
    return _responder(request, salida)


@router.get(
    "/estado/secciones/{clave}",
    response={200: EstadoSeccionSalida, **SIN_CAMBIOS, **NO_ENCONTRADO},
    summary="Mi estado: un tema con las series de todas sus tarjetas y periodos",
)
def seccion(request: HttpRequest, clave: str = Path(..., max_length=60)) -> HttpResponse:
    try:
        s = consultas.seccion(clave, _campana(request), LectorEstadoOrm())
    except consultas.NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    salida = EstadoSeccionSalida(
        clave=s.tema.clave,
        titulo=s.tema.titulo,
        entidad=_entidad(s.entidad),
        tarjetas=[
            EstadoTarjetaSalida(
                **_base(t.tarjeta, t.alto_px),
                centro=t.tarjeta.centro,  # type: ignore[arg-type]
                maximo=_texto(t.tarjeta.maximo),
                categorias=list(t.grafica.categorias),
                variantes=_variantes(t.grafica),
                marcas=list(t.grafica.marcas),
                notas_de_serie=list(t.grafica.notas),
                fuentes=list(t.grafica.fuentes),
                fecha_corte=t.grafica.fecha_corte,
                motivo_sin_dato=t.motivo_sin_dato,
                lectura=_lectura(t.lectura),
            )
            for t in s.tarjetas
        ],
    )
    return _responder(request, salida)
