"""Ruta del volumen de notas sin captura (C-38): `/api/entorno/volumen`.

Exige sesión con segundo factor (lo pone la API), pero no una campaña activa: cuenta piezas públicas de
bronce, que son compartidas y no tienen seguridad por fila (RF-G-03); no lee ni escribe nada de campaña. Lo
usan la pestaña «Volumen» de UI-08, el bloque de notas de UI-14 y la línea de UI-01.

Es un conteo automático de notas, nunca una encuesta (R10): la respuesta trae el rótulo, la fuente, la fecha
del corte, los absolutos y el medio propio aparte (R8, R11).
"""

from datetime import date, datetime

from django.http import HttpRequest
from django.utils import timezone
from ninja import Field, Query, Router, Schema

from veta.entorno.adaptadores.orm import lector_volumen
from veta.entorno.dominio import volumen as dominio
from veta.territorial.aplicacion import municipios as catalogo_municipios

router = Router(tags=["entorno"])

FUENTE = "Búsquedas automáticas de VETA en prensa (Google News y sitios con API de WordPress)"
NOTA = (
    "Las notas se cuentan por su fecha de publicación. Nadie las ha leído ni clasificado: el actor, el tema "
    "y el municipio son los de la búsqueda que encontró la nota, y el conteo depende de qué se busca y de "
    "cuándo se buscó."
)


class CeldaVolumenSalida(Schema):
    notas: int
    medio_propio: int
    pico: bool


class SerieVolumenSalida(Schema):
    clave: str
    nombre: str
    notas: int = Field(description="Notas en las semanas mostradas (todas, con el medio propio)")
    medio_propio: int
    semanas: list[CeldaVolumenSalida]


class PicoVolumenSalida(Schema):
    dimension: str = Field(description="total, actor, tema o municipio")
    clave: str
    nombre: str
    semana: date
    notas: int = Field(description="Notas independientes de la semana (sin medio propio)")
    previos: list[int]
    promedio: float


class MedioVolumenSalida(Schema):
    nombre: str
    medio_propio: bool
    notas: int


class CruceVolumenSalida(Schema):
    tema: str
    tema_nombre: str
    cvegeo: str
    municipio: str
    notas: int
    medio_propio: int


class ReglaPicoSalida(Schema):
    umbral: float
    semanas_previas: int
    minimo: int


class ResumenSemanaSalida(Schema):
    semana: date
    fin: date
    notas: int
    medio_propio: int
    tema: str | None
    tema_nombre: str | None
    tema_notas: int


class VolumenSalida(Schema):
    aviso: str = dominio.AVISO
    fuente: str = FUENTE
    nota: str = NOTA
    corte: datetime | None = Field(description="Cuándo encontró VETA la nota más reciente")
    desde: date
    hasta: date
    semanas: list[date] = Field(description="Lunes de cada semana mostrada; la última está en curso")
    en_curso: date
    cobertura_desde: date | None = Field(description="Primera semana con el mínimo de notas")
    regla: ReglaPicoSalida
    total: SerieVolumenSalida
    por_actor: list[SerieVolumenSalida]
    por_tema: list[SerieVolumenSalida]
    por_municipio: list[SerieVolumenSalida]
    medios: list[MedioVolumenSalida]
    picos: list[PicoVolumenSalida]
    tema_municipio: list[CruceVolumenSalida]
    ultima_cerrada: ResumenSemanaSalida
    notas_en_curso: int


def _serie(s: dominio.Serie, nombres: dict[str, str]) -> SerieVolumenSalida:
    return SerieVolumenSalida(
        clave=s.clave,
        nombre=nombres.get(s.clave, s.clave),
        notas=s.notas,
        medio_propio=s.medio_propio,
        semanas=[
            CeldaVolumenSalida(notas=c.notas, medio_propio=c.medio_propio, pico=c.pico) for c in s.semanas
        ],
    )


@router.get(
    "/entorno/volumen",
    response=VolumenSalida,
    summary="Conteo automático de notas por semana, actor, tema, municipio y medio (no es una encuesta)",
)
def volumen(
    request: HttpRequest,
    semanas: int = Query(
        dominio.SEMANAS_POR_OMISION,
        ge=dominio.SEMANAS_MINIMO,
        le=dominio.SEMANAS_MAXIMO,
        description="Semanas mostradas; la última es la que está en curso",
    ),
) -> VolumenSalida:
    leido = lector_volumen.leer()
    v = dominio.calcular(leido.notas, timezone.localdate(), semanas)
    municipios = catalogo_municipios.nombres_de_municipios()
    nombres = {
        "total": {"total": "Todas las notas"},
        "actor": leido.actores,
        "tema": leido.temas,
        "municipio": municipios,
    }
    r = v.ultima_cerrada
    return VolumenSalida(
        corte=leido.corte,
        desde=v.desde,
        hasta=v.hasta,
        semanas=list(v.semanas),
        en_curso=v.en_curso,
        cobertura_desde=v.cobertura_desde,
        regla=ReglaPicoSalida(
            umbral=float(dominio.REGLA.umbral),
            semanas_previas=dominio.REGLA.semanas_previas,
            minimo=dominio.REGLA.minimo,
        ),
        total=_serie(v.total, nombres["total"]),
        por_actor=[_serie(s, leido.actores) for s in v.por_actor],
        por_tema=[_serie(s, leido.temas) for s in v.por_tema],
        por_municipio=[_serie(s, municipios) for s in v.por_municipio],
        medios=[
            MedioVolumenSalida(nombre=m.medio, medio_propio=m.medio_propio, notas=m.notas) for m in v.medios
        ],
        picos=[
            PicoVolumenSalida(
                dimension=p.dimension,
                clave=p.clave,
                nombre=nombres[p.dimension].get(p.clave, p.clave),
                semana=p.semana,
                notas=p.notas,
                previos=list(p.previos),
                promedio=float(p.promedio),
            )
            for p in v.picos
        ],
        tema_municipio=[
            CruceVolumenSalida(
                tema=c.tema,
                tema_nombre=leido.temas.get(c.tema, c.tema),
                cvegeo=c.cvegeo,
                municipio=municipios.get(c.cvegeo, c.cvegeo),
                notas=c.notas,
                medio_propio=c.medio_propio,
            )
            for c in v.tema_municipio
        ],
        ultima_cerrada=ResumenSemanaSalida(
            semana=r.semana,
            fin=r.fin,
            notas=r.notas,
            medio_propio=r.medio_propio,
            tema=r.tema,
            tema_nombre=leido.temas.get(r.tema, r.tema) if r.tema else None,
            tema_notas=r.tema_notas,
        ),
        notas_en_curso=v.notas_en_curso,
    )
