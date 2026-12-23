"""Reglas del motor sobre encuestas publicadas por terceros (9 dic 2026; propuesta *Reglas nuevas del motor de
hallazgos*, R-14 y R-15). Puro, sin Django.

VETA no hace encuestas (R10): estas reglas describen lo que publicaron las casas y solo cuentan diferencias
por encima del margen que cada casa publicó, la misma regla prudente de `candidato_contra_partido` (R11). Sin
margen publicado no hay con qué medir, y la lectura queda fuera (la base de cálculo dice cuáles).

- `casas_no_coinciden` (R-14): en la encuesta más reciente de cada casa dentro de la ventana, quién va primero
  en cada escenario por intención bruta, solo si su ventaja sobre el segundo supera el margen publicado.
  Dispara si hay al menos dos primeros lugares distintos. Los escenarios no se mezclan: cada uno es una
  lectura.
- `tendencia_misma_casa` (R-15): la misma casa, el mismo escenario y la misma métrica en al menos
  `MINIMO_ENTREGAS` entregas, con la última dentro de la ventana. Cuenta el cambio de la primera a la última
  entrega cuando supera el mayor margen publicado de la serie; la oración da todos los valores para que se vea
  el camino (no exige que vaya siempre en la misma dirección).

Como las demás reglas de valores, la oración lleva los porcentajes publicados (valores de la evidencia) y no
conteos (decisión AB del plan de codificación).
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from veta.compartido.cifras import cifra

from .hallazgo import Evidencia, HallazgoPropuesto

REGLAS_ENCUESTAS = ("casas_no_coinciden", "tendencia_misma_casa")
METRICA_PRIMER_LUGAR = "intencion_bruta"  # la misma base para todas las casas (decisión del 10 nov 2026)
METRICAS_TENDENCIA = {"intencion_bruta": "intención bruta", "intencion_efectiva": "intención efectiva"}
MINIMO_ENTREGAS = 3
EVENTO = "Llega una encuesta nueva o un paquete nuevo del discurso"


@dataclass(frozen=True)
class IntencionEncuesta:
    """Un valor de intención de voto por candidato publicado en una encuesta, con lo que hace falta de su
    ficha."""

    encuesta_id: int
    encuesta: str  # clave
    casa: str
    fecha: date  # fin del levantamiento o, si no se publicó, la de la nota
    margen: Decimal | None
    medio_propio: bool
    escenario: str
    escenario_nombre: str
    metrica: str
    actor: str  # nombre
    actor_id: int | None  # id de oro.actor si es contendiente de la campaña; None si no
    contendiente: bool  # del tipo contendiente (no una opción como «No sabe» ni un partido)
    valor: Decimal


def _slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", texto.lower()).strip("_")


def _con_marca(xs: Iterable[IntencionEncuesta]) -> tuple[tuple[str, ...], str]:
    propio = any(x.medio_propio for x in xs)
    return (
        (("medio_propio",), " Incluye encuestas difundidas por un medio propio (R8).") if propio else ((), "")
    )


def reglas_encuestas(
    xs: Sequence[IntencionEncuesta], *, desde: date, hoy: date, dias: int
) -> list[HallazgoPropuesto]:
    return casas_no_coinciden(xs, desde=desde, hoy=hoy, dias=dias) + tendencias_misma_casa(
        xs, desde=desde, hoy=hoy, dias=dias
    )


# ------------------------------------------------------------------------------ R-14 casas que no coinciden


@dataclass(frozen=True)
class _Lectura:
    encuesta: IntencionEncuesta  # el primer lugar
    segundo: IntencionEncuesta
    con_otros_escenarios: bool


def _por_encuesta(lecturas: Sequence[_Lectura]) -> str:
    """«Casa (fecha)» por encuesta; si la encuesta tiene varios escenarios, cuáles («a» y «b»)."""
    grupos: dict[str, list[_Lectura]] = defaultdict(list)
    for lec in lecturas:
        grupos[lec.encuesta.encuesta].append(lec)
    partes = []
    for ls in grupos.values():
        x = ls[0].encuesta
        escenarios = (
            _y([f"«{lec.encuesta.escenario_nombre}»" for lec in ls]) if ls[0].con_otros_escenarios else ""
        )
        partes.append(f"{x.casa} ({x.fecha.isoformat()}{', ' + escenarios if escenarios else ''})")
    return ", ".join(partes)


def _y(partes: Sequence[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def casas_no_coinciden(
    xs: Sequence[IntencionEncuesta], *, desde: date, hoy: date, dias: int
) -> list[HallazgoPropuesto]:
    en_ventana = [
        x for x in xs if desde <= x.fecha <= hoy and x.metrica == METRICA_PRIMER_LUGAR and x.contendiente
    ]
    ultima: dict[str, tuple[date, str]] = {}
    for x in en_ventana:
        ultima[x.casa] = max(ultima.get(x.casa, (date.min, "")), (x.fecha, x.encuesta))
    recientes = [x for x in en_ventana if (x.fecha, x.encuesta) == ultima[x.casa]]
    por_escenario: dict[tuple[str, str], list[IntencionEncuesta]] = defaultdict(list)
    for x in recientes:
        por_escenario[(x.encuesta, x.escenario)].append(x)
    escenarios_por_encuesta: dict[str, set[str]] = defaultdict(set)
    for encuesta, escenario in por_escenario:
        escenarios_por_encuesta[encuesta].add(escenario)
    lecturas: list[_Lectura] = []
    fuera: list[dict[str, Any]] = []
    for (encuesta, _), grupo in sorted(por_escenario.items()):
        if len(grupo) < 2:
            continue
        primero, segundo = sorted(grupo, key=lambda x: (-x.valor, x.actor))[:2]
        motivo = None
        if primero.margen is None:
            motivo = "sin margen publicado"
        elif primero.valor - segundo.valor <= primero.margen:
            motivo = "ventaja dentro del margen"
        if motivo:
            fuera.append(
                {
                    "casa": primero.casa,
                    "encuesta": encuesta,
                    "escenario": primero.escenario_nombre,
                    "motivo": motivo,
                }
            )
            continue
        lecturas.append(_Lectura(primero, segundo, len(escenarios_por_encuesta[encuesta]) > 1))
    por_lider: dict[str, list[_Lectura]] = defaultdict(list)
    for lec in lecturas:
        por_lider[lec.encuesta.actor].append(lec)
    if len(por_lider) < 2:
        return []
    orden = sorted(por_lider.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    partes = [f"{lider} en {_por_encuesta(ls)}" for lider, ls in orden]
    texto = "; ".join(partes)
    oracion = (
        f"En la encuesta más reciente de cada casa desde el {desde.isoformat()}, las casas no coinciden "
        "en quién "
        f"va primero por encima del margen publicado: {texto}."
    )
    base = " ".join(
        f"{lec.encuesta.casa} {lec.encuesta.fecha.isoformat()} «{lec.encuesta.escenario_nombre}»: "
        f"{lec.encuesta.actor} {cifra(lec.encuesta.valor)}, {lec.segundo.actor} {cifra(lec.segundo.valor)}, "
        f"margen ±{cifra(lec.encuesta.margen or Decimal(0))}."
        for lec in lecturas
    )
    if fuera:
        base += " Fuera: " + "; ".join(f"{f['casa']} «{f['escenario']}» ({f['motivo']})" for f in fuera) + "."
    marcas, nota = _con_marca(lec.encuesta for lec in lecturas)
    vistas: dict[int, Evidencia] = {}
    for lec in lecturas:
        vistas.setdefault(
            lec.encuesta.encuesta_id, Evidencia("encuesta", lec.encuesta.encuesta_id, lec.encuesta.encuesta)
        )
    actores = sorted({lec.encuesta.actor_id for lec in lecturas if lec.encuesta.actor_id is not None})
    return [
        HallazgoPropuesto(
            regla="casas_no_coinciden",
            clave_regla="casas_no_coinciden:intencion_bruta",
            tipo="casas_no_coinciden",
            oracion=oracion,
            valores={"desde": desde.isoformat(), "lecturas": texto},
            evidencia=tuple(vistas.values()),
            confianza="media",
            fecha=hoy,
            caducidad=hoy + timedelta(days=dias),
            evento_caducidad=EVENTO,
            base_calculo=(
                "Intención bruta; un escenario por lectura; cuenta el primer lugar solo si su ventaja "
                "sobre el "
                f"segundo supera el margen publicado. {base}{nota}"
            ),
            marcas=marcas,
            actores=tuple(actores),
            datos={
                "desde": desde.isoformat(),
                "lideres": [
                    {
                        "actor": lider,
                        "lecturas": [
                            {
                                "casa": lec.encuesta.casa,
                                "encuesta": lec.encuesta.encuesta,
                                "fecha": lec.encuesta.fecha.isoformat(),
                                "escenario": lec.encuesta.escenario_nombre,
                                "valor": float(lec.encuesta.valor),
                                "segundo": lec.segundo.actor,
                                "valor_segundo": float(lec.segundo.valor),
                                "margen": float(lec.encuesta.margen or 0),
                            }
                            for lec in ls
                        ],
                    }
                    for lider, ls in orden
                ],
                "fuera": fuera,
            },
        )
    ]


# ---------------------------------------------------------------------------- R-15 tendencia en la misma casa


def tendencias_misma_casa(
    xs: Sequence[IntencionEncuesta], *, desde: date, hoy: date, dias: int
) -> list[HallazgoPropuesto]:
    grupos: dict[tuple[str, str, str], list[IntencionEncuesta]] = defaultdict(list)
    for x in xs:
        if x.metrica in METRICAS_TENDENCIA and x.fecha <= hoy:
            grupos[(x.casa, x.escenario, x.metrica)].append(x)
    hallazgos = []
    for (casa, escenario, metrica), grupo in sorted(grupos.items()):
        entregas = sorted({(x.fecha, x.encuesta) for x in grupo})
        if len(entregas) < MINIMO_ENTREGAS or entregas[-1][0] < desde:
            continue
        margenes = {x.encuesta: x.margen for x in grupo}
        if any(m is None for m in margenes.values()):
            continue
        margen = max(m for m in margenes.values() if m is not None)
        cambios = _cambios(grupo, [e for _, e in entregas], margen)
        if not cambios:
            continue
        x0 = grupo[0]
        fechas = ", ".join(f.isoformat() for f, _ in entregas)
        partes = "; ".join(
            f"{actor} {'sube' if d > 0 else 'baja'} {cifra(abs(d))} puntos ({_valores(vs)})"
            for actor, _, d, vs in cambios
        )
        oracion = (
            f"En las mediciones de {casa} con el escenario «{x0.escenario_nombre}» ({fechas}), de la "
            "primera a la "
            f"última la {METRICAS_TENDENCIA[metrica]} cambia más que el margen publicado (±{cifra(margen)}): "
            f"{partes}."
        )
        marcas, nota = _con_marca(grupo)
        evidencia = {x.encuesta_id: Evidencia("encuesta", x.encuesta_id, x.encuesta) for x in grupo}
        hallazgos.append(
            HallazgoPropuesto(
                regla="tendencia_misma_casa",
                clave_regla=f"tendencia_misma_casa:{_slug(casa)}:{escenario}:{metrica}",
                tipo="tendencia_misma_casa",
                oracion=oracion,
                valores={"fechas": fechas, "margen": cifra(margen), "cambios": partes},
                evidencia=tuple(evidencia.values()),
                confianza="media",
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad=EVENTO,
                base_calculo=(
                    f"Misma casa, mismo escenario y misma métrica en {len(entregas)} entregas. Cuenta "
                    "el cambio de "
                    "la primera a la última entrega si supera el mayor margen publicado de la serie; "
                    "solo actores "
                    f"presentes en todas las entregas. No es una prueba estadística (R11).{nota}"
                ),
                marcas=marcas,
                actores=tuple(sorted({aid for _, aid, _, _ in cambios if aid is not None})),
                datos={
                    "casa": casa,
                    "escenario": x0.escenario_nombre,
                    "metrica": METRICAS_TENDENCIA[metrica],
                    "margen": float(margen),
                    "fechas": [f.isoformat() for f, _ in entregas],
                    "series": [
                        {"actor": actor, "cambio": float(d), "valores": [float(v) for v in vs]}
                        for actor, _, d, vs in cambios
                    ],
                },
            )
        )
    return hallazgos


def _valores(vs: Sequence[Decimal]) -> str:
    return ", ".join(cifra(v) for v in vs)


def _cambios(
    grupo: Sequence[IntencionEncuesta], encuestas: Sequence[str], margen: Decimal
) -> list[tuple[str, int | None, Decimal, list[Decimal]]]:
    """(actor, actor_id, cambio, valores en orden) de los contendientes de la campaña presentes en todas las
    entregas cuyo cambio de la primera a la última supera el margen; los de mayor cambio primero."""
    por_actor: dict[str, dict[str, IntencionEncuesta]] = defaultdict(dict)
    for x in grupo:
        if x.actor_id is not None:  # solo los contendientes de la campaña
            por_actor[x.actor][x.encuesta] = x
    salida = []
    for actor, puntos in por_actor.items():
        if set(puntos) != set(encuestas):
            continue
        valores = [puntos[e].valor for e in encuestas]
        cambio = valores[-1] - valores[0]
        if abs(cambio) > margen:
            salida.append((actor, puntos[encuestas[0]].actor_id, cambio, valores))
    return sorted(salida, key=lambda c: (-abs(c[2]), c[0]))
