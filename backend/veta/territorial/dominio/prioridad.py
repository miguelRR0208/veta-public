"""Índice de prioridad (0 a 100) y afinidad temática por municipio (RF-M1-07; SRS; ADR-024).

- **Oportunidad electoral:** el valor de su segmento (disputa 1.0, recuperable 0.8, base 0.4, perdida 0.1 por
  defecto; configurable).
- **Peso electoral:** proporción de la lista nominal del municipio en el estado, dividida entre la proporción
  más alta de los 58 (ADR-024). Es lo mismo que dividir su lista entre la mayor.
- **Necesidad:** promedio de los percentiles estatales de los indicadores que la campaña marca como de
  necesidad, orientados por su `sentido`. Percentil de rango medio: (menores + (iguales − 1) / 2) / (n − 1),
  de 0 (el mejor) a 1 (el peor); con un solo municipio, 1/2. Los valores con CV de 30% o más o a través de
  una ruptura llegan como faltantes. Si falta más de la mitad de los indicadores, el componente se marca.
- **Déficit de atención:** el valor de su clasificación de cobertura (D-26): ignorado 1, solo de paso o solo
  de palabra 0.5, atendido 0 por defecto; configurable.
- **Quejas publicadas (E11, decisión del 12 nov):** documentos de todos los medios, incluido el medio propio
  (C-19, decisión del usuario del 13 nov 2026), con señales de demanda ciudadana del municipio en los
  meses de la demanda, divididos entre los del municipio con más. Peso 0 por omisión: con 0, 1 o 2
  documentos por municipio pesaría más la cobertura de prensa que el problema. Es señal de quien publica,
  no de la población (R10). Nunca falta: sin demanda vale 0.
- **Índice:** suma ponderada de los componentes con pesos que suman 100. Si falta un componente no
  se calcula (no se rellena con ceros) y se dice cuál falta.
- **Afinidad temática:** proporción de los temas de mayor necesidad en los que el candidato tiene al menos
  una propuesta. No suma al índice; es debilidad si los temas cubiertos no pasan del umbral (0 por defecto).
"""

from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass, fields
from fractions import Fraction

COMPONENTES = ("oportunidad", "peso_electoral", "necesidad", "deficit_atencion", "quejas")
SENTIDOS = ("mas_es_peor", "mas_es_mejor")


class PrioridadInvalida(ValueError):
    pass


@dataclass(frozen=True)
class Componentes:
    oportunidad: Fraction | None
    peso_electoral: Fraction | None
    necesidad: Fraction | None
    deficit_atencion: Fraction | None
    quejas: Fraction | None = Fraction(0)

    def faltantes(self) -> tuple[str, ...]:
        return tuple(f.name for f in fields(self) if getattr(self, f.name) is None)


@dataclass(frozen=True)
class Afinidad:
    valor: Fraction | None
    temas: tuple[str, ...]
    cubiertos: tuple[str, ...]
    debilidad: bool


def peso_electoral(listas: Mapping[str, int]) -> dict[str, Fraction]:
    mayor = max(listas.values(), default=0)
    if mayor <= 0:
        return {clave: Fraction(0) for clave in listas}
    return {clave: Fraction(lista, mayor) for clave, lista in listas.items()}


def quejas(documentos: Mapping[str, int], municipios: Sequence[str]) -> dict[str, Fraction]:
    """Documentos de quejas de cada municipio entre los del que más tiene (0 si nadie tiene)."""
    mayor = max((documentos.get(m, 0) for m in municipios), default=0)
    if mayor <= 0:
        return {m: Fraction(0) for m in municipios}
    return {m: Fraction(documentos.get(m, 0), mayor) for m in municipios}


def percentiles(valores: Mapping[str, Fraction], sentido: str) -> dict[str, Fraction]:
    """Percentil estatal de necesidad de cada territorio: 1 es el de mayor necesidad."""
    if sentido not in SENTIDOS:
        raise PrioridadInvalida(f"Un indicador con sentido «{sentido}» no mide necesidad")
    n = len(valores)
    if n == 0:
        return {}
    if n == 1:
        return {clave: Fraction(1, 2) for clave in valores}
    todos = list(valores.values())
    resultado: dict[str, Fraction] = {}
    for clave, valor in valores.items():
        menores = sum(1 for v in todos if v < valor)
        iguales = sum(1 for v in todos if v == valor)
        rango = (Fraction(menores) + Fraction(iguales - 1, 2)) / (n - 1)
        resultado[clave] = rango if sentido == "mas_es_peor" else 1 - rango
    return resultado


def necesidad(por_indicador: Mapping[str, Fraction | None]) -> tuple[Fraction | None, bool]:
    """Promedio de los percentiles disponibles y si el componente queda marcado."""
    presentes = [v for v in por_indicador.values() if v is not None]
    if not presentes:
        return None, True
    faltan = len(por_indicador) - len(presentes)
    return sum(presentes, Fraction(0)) / len(presentes), faltan * 2 > len(por_indicador)


def necesidad_por_grupo(
    por_indicador: Mapping[str, Fraction], grupo: Mapping[str, str]
) -> dict[str, Fraction]:
    """Necesidad de cada tema (o ámbito): promedio de los percentiles de sus indicadores."""
    sumas: dict[str, list[Fraction]] = {}
    for indicador, valor in por_indicador.items():
        if indicador in grupo:
            sumas.setdefault(grupo[indicador], []).append(valor)
    return {g: sum(v, Fraction(0)) / len(v) for g, v in sumas.items()}


def oportunidad(segmento: str | None, valores: Mapping[str, Fraction]) -> Fraction | None:
    return None if segmento is None else valores[segmento]


def deficit_atencion(clasificacion: str | None, valores: Mapping[str, Fraction]) -> Fraction | None:
    return None if clasificacion is None else valores[clasificacion]


def indice(componentes: Componentes, pesos: Mapping[str, Fraction]) -> Fraction | None:
    if componentes.faltantes():
        return None
    # Un componente sin peso (configuraciones anteriores a E11) pesa 0.
    return sum((pesos.get(c, Fraction(0)) * getattr(componentes, c) for c in COMPONENTES), Fraction(0))


def afinidad(
    necesidad_por_tema: Mapping[str, Fraction], temas_con_propuesta: Set[str], cuantos: int, umbral: int
) -> Afinidad:
    principales = tuple(sorted(necesidad_por_tema, key=lambda t: (-necesidad_por_tema[t], t))[:cuantos])
    if not principales:
        return Afinidad(None, (), (), False)
    cubiertos = tuple(t for t in principales if t in temas_con_propuesta)
    return Afinidad(
        Fraction(len(cubiertos), len(principales)), principales, cubiertos, len(cubiertos) <= umbral
    )
