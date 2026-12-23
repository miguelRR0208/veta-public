"""Segmentación electoral desde el punto de vista de la campaña (RF-G-04, RF-M1-07).

Definiciones del SRS («Definiciones de cálculo del Módulo 1») con las decisiones de E4 (4 nov):

- **Bloques (decisiones B y C).** La campaña suma los votos de sus partidos (ya repartidos con ADR-017). Los
  rivales se agrupan con la misma regla: las coaliciones del catálogo vigente, sin los partidos de la
  campaña; los partidos e independientes que no están en ninguna cuentan solos. La alianza de hoy se mide
  sobre los resultados pasados: es un supuesto y se muestra como tal.
- **Combinar (ADR-024, ADR-027).** El porcentaje actual es el promedio ponderado por las elecciones de
  referencia; el mejor histórico, el máximo entre esas mismas elecciones. Si al territorio le falta una
  elección, los pesos se reparten entre las que tienen dato y el resultado queda marcado `incompleto`
  (decisión F: se muestra siempre la marca, nunca se rellena el dato). Si alguna viene de otro marco por
  correspondencia, queda marcado `estimado` (ADR-018).
- **Votos (decisión E).** Votos perdidos, brecha y abstención se expresan sobre la lista nominal, como dice
  el SRS (supone participación total; la etiqueta lo dice). El segmento no depende de esa base: compara
  puntos porcentuales.
- **Segmento (D-25).** Base: gana por más del margen. Disputa: gana o pierde por el margen o menos
  (exactamente el margen es disputa). Recuperable: pierde por más del margen, pero los votos perdidos
  cubren la brecha. Perdida: lo perdido no alcanza.

Porcentajes como fracciones de 0 a 1; el margen, en puntos (0 a 100). Todo es exacto (`Fraction`). Describe
patrones agregados de resultados publicados: no es pronóstico ni encuesta (R10, R11).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction


class BloquesInvalidos(ValueError):
    pass


@dataclass(frozen=True)
class ResultadoReferencia:
    """Una elección de referencia en un territorio. `votos` trae partidos (ya repartidos) e independientes;
    `votacion_total` incluye además nulos y no registrados."""

    votos: Mapping[str, Fraction]
    votacion_total: Fraction
    participacion: Fraction | None = None
    estimado: bool = False


@dataclass(frozen=True)
class Referencia:
    peso: Fraction
    resultado: ResultadoReferencia | None  # None: el territorio no tiene dato en esa elección


@dataclass(frozen=True)
class Combinado:
    porcentaje_actual: Fraction
    mejor_porcentaje_historico: Fraction
    rivales: Mapping[str, Fraction]
    primer_rival: str | None
    porcentaje_primer_rival: Fraction
    participacion: Fraction | None
    estimado: bool
    incompleto: bool
    elecciones_usadas: int


@dataclass(frozen=True)
class Segmentacion:
    combinado: Combinado
    margen: Fraction  # puntos: actual menos el primer rival
    votos_perdidos: Fraction | None
    brecha_para_ganar: Fraction | None
    abstencion: Fraction | None
    segmento: str


def clave_bloque(partidos: frozenset[str]) -> str:
    return "+".join(sorted(partidos))


def agrupar(
    votos: Mapping[str, Fraction], campana: frozenset[str], coaliciones: Sequence[frozenset[str]]
) -> tuple[Fraction, dict[str, Fraction]]:
    """Votos de la campaña y de cada bloque rival."""
    bloque_de: dict[str, str] = {}
    for coalicion in coaliciones:
        miembros = coalicion - campana
        if not miembros:
            continue
        clave = clave_bloque(miembros)
        for partido in miembros:
            if partido in bloque_de and bloque_de[partido] != clave:
                raise BloquesInvalidos(f"El partido «{partido}» está en dos coaliciones rivales")
            bloque_de[partido] = clave
    propios = Fraction(0)
    rivales: dict[str, Fraction] = {}
    for opcion, cantidad in votos.items():
        if opcion in campana:
            propios += cantidad
            continue
        clave = bloque_de.get(opcion, opcion)
        rivales[clave] = rivales.get(clave, Fraction(0)) + cantidad
    return propios, rivales


def combinar(
    referencias: Sequence[Referencia], campana: frozenset[str], coaliciones: Sequence[frozenset[str]]
) -> Combinado | None:
    disponibles = [
        (r.peso, r.resultado)
        for r in referencias
        if r.resultado is not None and r.resultado.votacion_total > 0
    ]
    peso_total = sum((p for p, _ in disponibles), Fraction(0))
    if not disponibles or peso_total <= 0:
        return None
    actual = Fraction(0)
    mejor: Fraction | None = None
    rivales: dict[str, Fraction] = {}
    for peso, resultado in disponibles:
        propios, por_rival = agrupar(resultado.votos, campana, coaliciones)
        porcentaje = propios / resultado.votacion_total
        actual += peso * porcentaje
        mejor = porcentaje if mejor is None else max(mejor, porcentaje)
        for clave, cantidad in por_rival.items():
            rivales[clave] = rivales.get(clave, Fraction(0)) + peso * cantidad / resultado.votacion_total
    rivales = {k: v / peso_total for k, v in rivales.items()}
    primero = max(sorted(rivales), key=lambda k: rivales[k]) if rivales else None
    con_participacion = [(p, r.participacion) for p, r in disponibles if r.participacion is not None]
    peso_participacion = sum((p for p, _ in con_participacion), Fraction(0))
    participacion = (
        sum((p * v for p, v in con_participacion), Fraction(0)) / peso_participacion
        if con_participacion and peso_participacion > 0
        else None
    )
    if mejor is None:  # no ocurre: hay al menos una elección disponible
        return None
    return Combinado(
        porcentaje_actual=actual / peso_total,
        mejor_porcentaje_historico=mejor,
        rivales=rivales,
        primer_rival=primero,
        porcentaje_primer_rival=rivales[primero] if primero is not None else Fraction(0),
        participacion=participacion,
        estimado=any(r.estimado for _, r in disponibles),
        incompleto=len(disponibles) < len(referencias),
        elecciones_usadas=len(disponibles),
    )


def segmento(margen: Fraction, margen_disputa: Fraction, perdidos: Fraction, brecha: Fraction) -> str:
    """Regla del SRS con el margen en puntos; `perdidos` y `brecha` en la misma unidad."""
    if abs(margen) <= margen_disputa:
        return "disputa"
    if margen > 0:
        return "base"
    return "recuperable" if perdidos >= brecha else "perdida"


def segmentar(combinado: Combinado, margen_disputa: Fraction, lista_nominal: int | None) -> Segmentacion:
    c = combinado
    margen = (c.porcentaje_actual - c.porcentaje_primer_rival) * 100
    perdidos = max(Fraction(0), c.mejor_porcentaje_historico - c.porcentaje_actual)
    brecha = max(Fraction(0), c.porcentaje_primer_rival - c.porcentaje_actual)
    con_lista = lista_nominal is not None and lista_nominal > 0
    return Segmentacion(
        combinado=c,
        margen=margen,
        votos_perdidos=perdidos * lista_nominal if con_lista and lista_nominal else None,
        brecha_para_ganar=brecha * lista_nominal if con_lista and lista_nominal else None,
        abstencion=(
            (1 - c.participacion) * lista_nominal
            if con_lista and lista_nominal and c.participacion is not None
            else None
        ),
        segmento=segmento(margen, margen_disputa, perdidos, brecha),
    )
