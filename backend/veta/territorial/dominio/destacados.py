"""«Lo que destaca» de cada municipio (RF-M1-04, UI-04; E5, decisiones Y y AF). Puro, sin Django.

Sobre todos los indicadores con valor municipal del periodo más reciente, con los parámetros de la campaña
(ADR-024: `lugares_extremos` y `percentil_cambio`) y los criterios compartidos con el motor de hallazgos
(`veta.compartido.destacados`):

- `extremo_alto` / `extremo_bajo`: está en los primeros o en los últimos lugares del estado. «Alto» y «bajo»
  hablan del valor, no de si es bueno: en «más es peor» el lugar 1 es el valor más bajo.
- `cambio_fuerte`: su cambio entre periodos (misma metodología) está en el percentil o más del estado.

La explicación es texto llano con las cifras del propio dato (R11: describe, no interpreta). Los valores de
precisión baja no destacan; las marcas de cuidado (por ejemplo, `estimado`) viajan con el destacado.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from veta.compartido.cifras import cifra, sufijo
from veta.compartido.destacados import confianza_dato, lados_extremos, marcas_de_cuidado, umbral_cambio

REGLAS = ("extremo_alto", "extremo_bajo", "cambio_fuerte")


@dataclass(frozen=True)
class ValorParaDestacar:
    valor_id: int
    territorio_id: int
    indicador_id: int
    indicador: str
    unidad: str
    sentido: str
    periodo: str
    valor: Decimal
    valor_estatal: Decimal | None
    lugar: int
    total: int
    cv: Decimal | None
    marcas: tuple[str, ...]
    fuente: str
    valor_anterior: Decimal | None = None
    periodo_anterior: str | None = None


@dataclass(frozen=True)
class Destacado:
    territorio_id: int
    indicador_id: int
    valor_id: int
    regla: str
    explicacion: str
    marcas: tuple[str, ...] = ()


def _extremo(v: ValorParaDestacar, alto: bool, n: int) -> str:
    u = sufijo(v.unidad)
    lado = "altos" if alto else "bajos"
    inicio = (
        f"Tiene el valor más {lado[:-1]} del estado"
        if n == 1
        else f"Está entre los {n} valores más {lado} del estado"
    )
    texto = f"{inicio}: {cifra(v.valor)}{u}, lugar {v.lugar} de {v.total}"
    if v.valor_estatal is not None:
        texto += f"; el valor estatal es {cifra(v.valor_estatal)}{u}"
    orden = "los lugares van de mayor a menor valor" if v.sentido == "neutro" else "el lugar 1 es el mejor"
    return f"{texto}; {orden} ({v.fuente}, {v.periodo})."


def _cambio(v: ValorParaDestacar, percentil: Decimal, n: int) -> str:
    u = sufijo(v.unidad)
    antes = cifra(v.valor_anterior or Decimal(0))
    return (
        f"Uno de los cambios más fuertes del estado: pasó de {antes}{u} en {v.periodo_anterior} a "
        f"{cifra(v.valor)}{u} en {v.periodo}; el cambio está en el percentil {cifra(percentil)} o más de "
        f"los {n} municipios con dato en ambos periodos ({v.fuente})."
    )


def destacados(valores: Iterable[ValorParaDestacar], *, lugares: int, percentil: Decimal) -> list[Destacado]:
    grupos: dict[int, list[ValorParaDestacar]] = defaultdict(list)
    for v in valores:
        if confianza_dato(v.cv, v.marcas) is not None:
            grupos[v.indicador_id].append(v)
    filas: list[Destacado] = []
    for indicador_id in sorted(grupos):
        grupo = sorted(grupos[indicador_id], key=lambda v: (v.lugar, v.territorio_id))
        total = max(v.total for v in grupo)
        primeros, ultimos = lados_extremos(grupo, lambda v: v.lugar, total=total, n=lugares)
        for lado, elegidos in (("primeros", primeros), ("ultimos", ultimos)):
            for v in elegidos:
                alto = (lado == "primeros") != (v.sentido == "mas_es_peor")
                filas.append(
                    Destacado(
                        v.territorio_id,
                        indicador_id,
                        v.valor_id,
                        "extremo_alto" if alto else "extremo_bajo",
                        _extremo(v, alto, lugares),
                        marcas_de_cuidado(v.marcas),
                    )
                )
        con = [v for v in grupo if v.valor_anterior is not None]
        umbral = umbral_cambio((v.valor - (v.valor_anterior or Decimal(0)) for v in con), percentil)
        if umbral is None:
            continue
        for v in con:
            if abs(v.valor - (v.valor_anterior or Decimal(0))) >= umbral:
                filas.append(
                    Destacado(
                        v.territorio_id,
                        indicador_id,
                        v.valor_id,
                        "cambio_fuerte",
                        _cambio(v, percentil, len(con)),
                        marcas_de_cuidado(v.marcas),
                    )
                )
    return filas
