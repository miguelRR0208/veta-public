"""Consultas de «Mi estado» (UI-15; RF-M1-15, RF-M1-03, RF-M1-09; ADR-043).

Dos lecturas: el **índice** (la estructura completa, las cifras titulares y qué tarjetas tienen dato, sin
series) y una **sección** (un tema con las series de todas sus tarjetas y periodos). Son datos públicos de la
entidad: la campaña activa solo decide de qué entidad se trata. Nada se calcula aquí: las cifras son las de
oro; una tarjeta sin datos viaja vacía con su motivo («En espera de su fuente») y nunca con ceros (R11).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from veta.territorial.dominio.estado import ALTOS, SIN_DATOS, Grafica, Punto, Referencias, armar
from veta.territorial.puertos.estado import (
    EntidadLeida,
    LectorEstado,
    LecturaVisible,
    TarjetaLeida,
    TemaLeido,
)

INDICADOR_POBLACION = "I-001.POBTOT"  # cifra protagonista de la portada y color del minimapa
MOTIVO_GENERICO = "Todavía no hay datos cargados para esta gráfica."


class NoEncontrado(LookupError):
    """No hay entidad que mostrar o el tema pedido no existe."""


@dataclass(frozen=True)
class Titular:
    """Una cifra del mosaico: la más reciente del indicador para la entidad."""

    indicador: str
    etiqueta: str
    valor: Decimal
    unidad: str
    periodo: str
    fuente: str | None
    fecha_corte: date | None
    dato_id: int
    marcas: tuple[str, ...]
    es_reserva: bool  # suple a la cifra titular del tema mientras su fuente no esté cargada
    referencia: Decimal | None = None  # E13, sesión 5: la cifra nacional del mismo periodo


@dataclass(frozen=True)
class TarjetaEnIndice:
    tarjeta: TarjetaLeida
    alto_px: int | None
    con_datos: bool
    motivo_sin_dato: str | None  # solo si no hay datos: la tarjeta vacía se pinta sin pedir su sección
    # E13, sesión 6: trae cifra clave y lectura revisadas; el esqueleto reserva su lugar.
    con_lectura: bool = False


@dataclass(frozen=True)
class SubtemaEnIndice:
    tema: TemaLeido
    tarjetas: tuple[TarjetaEnIndice, ...]


@dataclass(frozen=True)
class TemaEnIndice:
    tema: TemaLeido
    titular: Titular | None
    subtemas: tuple[SubtemaEnIndice, ...]
    resumen: LecturaVisible | None = None  # E13, sesión 6: solo si el operador la revisó


@dataclass(frozen=True)
class Indice:
    entidad: EntidadLeida
    poblacion: Titular | None
    temas: tuple[TemaEnIndice, ...]


@dataclass(frozen=True)
class TarjetaConDatos:
    tarjeta: TarjetaLeida
    alto_px: int | None
    grafica: Grafica
    motivo_sin_dato: str | None
    lectura: LecturaVisible | None = None  # E13, sesión 6: cifra clave y lectura, solo si está revisada


@dataclass(frozen=True)
class Seccion:
    entidad: EntidadLeida
    tema: TemaLeido
    tarjetas: tuple[TarjetaConDatos, ...]


def _entidad(campana_id: int | None, lector: LectorEstado) -> EntidadLeida:
    entidad = lector.entidad(campana_id)
    if entidad is None:
        raise NoEncontrado("no hay una entidad cargada que mostrar")
    return entidad


def _mas_reciente(puntos: Sequence[Punto]) -> Punto | None:
    con_valor = [p for p in puntos if p.valor is not None]
    return max(con_valor, key=lambda p: (p.inicio, p.fin, p.metodologia_id), default=None)


def _titular(
    indicador: str | None,
    etiqueta: str | None,
    puntos: dict[str, list[Punto]],
    unidades: dict[str, str],
    *,
    es_reserva: bool,
    referencias: Referencias | None = None,
) -> Titular | None:
    if not indicador or not etiqueta:
        return None
    punto = _mas_reciente(puntos.get(indicador, ()))
    if punto is None or punto.valor is None:
        return None
    return Titular(
        indicador=indicador,
        etiqueta=etiqueta,
        valor=punto.valor,
        unidad=unidades.get(indicador, "otro"),
        periodo=punto.periodo,
        fuente=punto.fuente,
        fecha_corte=punto.fecha_corte,
        dato_id=punto.dato_id,
        marcas=punto.marcas,
        es_reserva=es_reserva,
        referencia=(referencias or {}).get(indicador, {}).get(punto.periodo),
    )


def _en_indice(t: TarjetaLeida, con_datos: bool, con_lectura: bool = False) -> TarjetaEnIndice:
    return TarjetaEnIndice(
        tarjeta=t,
        alto_px=ALTOS[t.alto],
        con_datos=con_datos,
        motivo_sin_dato=None if con_datos else (t.motivo_sin_dato or MOTIVO_GENERICO),
        con_lectura=con_datos and t.con_lectura and con_lectura,
    )


def indice(campana_id: int | None, lector: LectorEstado) -> Indice:
    entidad = _entidad(campana_id, lector)
    todos = lector.temas()
    tarjetas = lector.tarjetas()
    series = lector.series([t.clave for t in tarjetas])
    de_series = sorted({s.indicador for definidas in series.values() for s in definidas})
    con_datos = lector.con_datos(entidad.cvegeo, de_series)

    de_titulares = sorted(
        {INDICADOR_POBLACION}
        | {c for t in todos for c in (t.titular_indicador, t.reserva_indicador) if c is not None}
    )
    puntos = lector.puntos(entidad.cvegeo, de_titulares)
    unidades = lector.unidades(de_titulares)
    referencias = lector.referencias(de_titulares)
    lecturas = lector.lecturas(entidad.cvegeo)

    temas: list[TemaEnIndice] = []
    for tema in (t for t in todos if t.padre is None):
        subtemas = tuple(
            SubtemaEnIndice(
                tema=st,
                tarjetas=tuple(
                    _en_indice(
                        t,
                        any(s.indicador in con_datos for s in series[t.clave]),
                        ("tarjeta", t.clave) in lecturas,
                    )
                    for t in tarjetas
                    if t.subtema == st.clave
                ),
            )
            for st in todos
            if st.padre == tema.clave
        )
        titular = _titular(
            tema.titular_indicador,
            tema.titular_etiqueta,
            puntos,
            unidades,
            es_reserva=False,
            referencias=referencias,
        ) or _titular(
            tema.reserva_indicador,
            tema.reserva_etiqueta,
            puntos,
            unidades,
            es_reserva=True,
            referencias=referencias,
        )
        temas.append(
            TemaEnIndice(
                tema=tema, titular=titular, subtemas=subtemas, resumen=lecturas.get(("tema", tema.clave))
            )
        )
    return Indice(
        entidad=entidad,
        poblacion=_titular(INDICADOR_POBLACION, "Población", puntos, unidades, es_reserva=False),
        temas=tuple(temas),
    )


def seccion(clave: str, campana_id: int | None, lector: LectorEstado) -> Seccion:
    entidad = _entidad(campana_id, lector)
    tema = next((t for t in lector.temas() if t.clave == clave and t.padre is None), None)
    if tema is None:
        raise NoEncontrado(f"el tema «{clave}» no existe")
    tarjetas = lector.tarjetas(clave)
    series = lector.series([t.clave for t in tarjetas])
    indicadores = sorted({s.indicador for definidas in series.values() for s in definidas})
    puntos = lector.puntos(entidad.cvegeo, indicadores)
    referencias = lector.referencias(indicadores)
    lecturas = lector.lecturas(entidad.cvegeo)
    armadas: list[TarjetaConDatos] = []
    for t in tarjetas:
        grafica = armar(t.eje, series[t.clave], puntos, referencias)
        if not grafica.con_datos:
            grafica = SIN_DATOS
        armadas.append(
            TarjetaConDatos(
                tarjeta=t,
                alto_px=ALTOS[t.alto],
                grafica=grafica,
                motivo_sin_dato=None if grafica.con_datos else (t.motivo_sin_dato or MOTIVO_GENERICO),
                lectura=lecturas.get(("tarjeta", t.clave)) if t.con_lectura and grafica.con_datos else None,
            )
        )
    return Seccion(entidad=entidad, tema=tema, tarjetas=tuple(armadas))
