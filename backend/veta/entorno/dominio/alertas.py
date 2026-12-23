"""Regla de alerta de la conversación (ADR-019; RF-M3-03, RF-G-05): código puro.

Una semana cerrada (lunes a domingo, por fecha de publicación) alerta cuando lo que dice un actor, lo que
dicen de un actor o lo que se dice de un tema llega al menos a `umbral` veces el promedio de las
`semanas_previas` semanas anteriores y alcanza el mínimo absoluto `minimo` (con 1 o 2 menciones la regla
dispara fácil; decisión del 11 nov). Por municipio los conteos son casi siempre 0, 1 o 2, así que se cuenta
en bloques de `semanas_municipio` semanas que terminan en la semana evaluada.

La alerta describe a quien publica, no a la población (R10): lleva siempre los conteos absolutos, las
afirmaciones y los documentos que la sostienen y el medio propio aparte (R8), para que una persona juzgue.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from veta.entorno.dominio.conversacion import Mencion, agrupar, semana

DIMENSIONES: dict[str, Callable[[Mencion], Iterable[str]]] = {
    "actor": lambda m: [m.actor],  # lo que dice el actor
    "sobre": lambda m: [a for a in m.sobre if a != m.actor],  # lo que dicen de él
    "tema": lambda m: [m.tema],
}


@dataclass(frozen=True)
class ReglaAlerta:
    umbral: Decimal
    semanas_previas: int
    minimo: int
    semanas_municipio: int

    def __post_init__(self) -> None:
        if self.umbral <= 0:
            raise ValueError("El umbral de la alerta debe ser mayor que cero")
        if self.semanas_previas < 1:
            raise ValueError("La alerta compara contra al menos una semana anterior")
        if self.minimo < 0:
            raise ValueError("El mínimo de menciones de una alerta no puede ser negativo")
        if self.semanas_municipio < 1:
            raise ValueError("El bloque municipal es de al menos una semana")


@dataclass(frozen=True)
class Alerta:
    alcance: str  # estatal o municipal
    dimension: str  # actor, sobre o tema
    sujeto: str  # clave del actor o del tema
    cvegeo: str | None
    inicio: date
    fin: date
    conteo: int
    previos: tuple[int, ...]  # del bloque más antiguo al más cercano
    promedio: Decimal
    umbral: Decimal
    medio_propio: int
    claves: tuple[str, ...]  # afirmaciones del bloque evaluado
    documentos: tuple[str, ...]


def ultima_semana_cerrada(hoy: date) -> date:
    """Lunes de la última semana completa antes de `hoy`."""
    return semana(hoy) - timedelta(weeks=1)


def evaluar(menciones: Iterable[Mencion], semana_evaluada: date, regla: ReglaAlerta) -> list[Alerta]:
    """Alertas de la semana que empieza en `semana_evaluada` (un lunes), estatales y por municipio."""
    lista = list(menciones)
    alertas = _evaluar(lista, semana_evaluada, 1, regla, None)
    por_municipio = agrupar(lista, lambda m: m.municipios)
    for cvegeo, suyas in sorted(por_municipio.items()):
        alertas += _evaluar(suyas, semana_evaluada, regla.semanas_municipio, regla, cvegeo)
    return sorted(alertas, key=lambda x: (x.alcance, -x.conteo, x.dimension, x.sujeto, x.cvegeo or ""))


def _evaluar(
    menciones: list[Mencion], semana_evaluada: date, semanas: int, regla: ReglaAlerta, cvegeo: str | None
) -> list[Alerta]:
    lunes = semana(semana_evaluada)
    fin = lunes + timedelta(days=6)
    bloque = timedelta(weeks=semanas)
    inicio = fin - bloque + timedelta(days=1)
    alertas: list[Alerta] = []
    for dimension, llaves in DIMENSIONES.items():
        for sujeto, suyas in sorted(agrupar(menciones, llaves).items()):
            actuales = [m for m in suyas if inicio <= m.fecha <= fin]
            previos = tuple(
                sum(inicio - bloque * k <= m.fecha < inicio - bloque * (k - 1) for m in suyas)
                for k in range(regla.semanas_previas, 0, -1)
            )
            promedio = Decimal(sum(previos)) / len(previos)
            conteo = len(actuales)
            if conteo < max(regla.minimo, 1) or Decimal(conteo) < regla.umbral * promedio:
                continue
            alertas.append(
                Alerta(
                    alcance="estatal" if cvegeo is None else "municipal",
                    dimension=dimension,
                    sujeto=sujeto,
                    cvegeo=cvegeo,
                    inicio=inicio,
                    fin=fin,
                    conteo=conteo,
                    previos=previos,
                    promedio=promedio,
                    umbral=regla.umbral,
                    medio_propio=sum(m.medio_propio for m in actuales),
                    claves=tuple(sorted(m.clave for m in actuales)),
                    documentos=tuple(sorted({m.documento for m in actuales})),
                )
            )
    return alertas
