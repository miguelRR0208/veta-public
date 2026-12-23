"""Oraciones de lectura de «Mi estado» (UI-15; RF-M1-15; E13, sesión 6). Puro, sin Django.

Las oraciones salen de plantillas aplicadas a la gráfica ya armada: ningún número se escribe a mano (R11).
Describen y no recomiendan (VETA informa). Una cifra de precisión baja (CV de 30 % o más) no se lee.

- `mayor` (eje por categoría): la categoría más alta del periodo más reciente y la segunda («Lo más alto en
  2025: servicios personales, 37.3 %; en segundo lugar, …»; sin verbo que concuerde con la categoría, que
  puede ser plural); en la lectura de la tarjeta, además, el cambio frente al periodo anterior (en puntos,
  solo si la unidad es %) y la cifra nacional si la fuente la publica.
- `ultimo` (eje por periodo): la cifra más reciente de la serie principal y la anterior; en la lectura, el
  intervalo en que se ha movido desde su primer periodo y la cifra nacional. Si la serie se llama «Total»,
  la oración la nombra con el título de la tarjeta («Víctimas de delito: …»), no «Total: …».
- `valor`: la única cifra del periodo más reciente (una cuadrícula o un medidor).
- `parte` (fase 4, dic 2026; eje por categoría, tarjetas de segmentos): el total del periodo más reciente, el
  grupo mayor y el que le sigue, con su parte del total («En 2026 hay 4000 escuelas; el grupo mayor es …,
  2186 (54.7 %), y le sigue …»). Solo si se leen todas las categorías (sin una, el total sería otro) y la
  unidad no es %. La parte se calcula con las cifras de la gráfica (R11).

Cada lectura trae la oración `principal` (la que entra al resumen del tema), la lectura completa de la
tarjeta y los textos de los que sale cada número (`valores`), para revisar otra redacción con la misma regla
de los datos citables.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from veta.compartido.cifras import cifra

from .estado import Grafica, SerieArmada

PLANTILLAS = ("mayor", "ultimo", "valor", "parte")
PRECISION_BAJA = "precision_baja"


@dataclass(frozen=True)
class Lectura:
    periodo: str
    cifra: Decimal
    cifra_texto: str  # «74 %»
    etiqueta: str  # de qué es la cifra clave («Inseguridad y delincuencia»)
    principal: str
    texto: str
    valores: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Resumen:
    periodo: str  # los periodos de las lecturas que lo forman, separados por «; »
    texto: str
    valores: dict[str, str]


def validar_plantilla(clave: str, plantilla: str, eje: str) -> None:
    """La semilla solo puede pedir una plantilla que exista y que sirva para el eje de la tarjeta."""
    if not plantilla:
        return
    if plantilla not in PLANTILLAS:
        raise ValueError(f"tarjeta «{clave}»: la plantilla «{plantilla}» no existe ({', '.join(PLANTILLAS)})")
    if plantilla in ("mayor", "parte") and eje != "categoria":
        raise ValueError(f"tarjeta «{clave}»: la plantilla «{plantilla}» pide eje por categoría")
    if plantilla == "ultimo" and eje != "periodo":
        raise ValueError(f"tarjeta «{clave}»: la plantilla «ultimo» pide eje por periodo")


def con_unidad(valor: Decimal, unidad: str) -> str:
    texto = cifra(valor)
    return f"{texto} %" if unidad == "%" else f"{texto} {unidad}".rstrip()


def _minuscula(texto: str) -> str:
    """«Corrupción» → «corrupción» dentro de una oración; una sigla («IMSS») se queda como está."""
    if len(texto) > 1 and texto[0].isupper() and texto[1].islower():
        return texto[0].lower() + texto[1:]
    return texto


def _mayuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _principal(series: Sequence[SerieArmada]) -> SerieArmada | None:
    """La serie que se lee: la única o la llamada «Total»."""
    if len(series) == 1:
        return series[0]
    return next((s for s in series if s.nombre.casefold() == "total"), None)


def _nombre(nombre: str, titulo: str) -> str:
    """«Total» no dice de qué es la cifra: en la oración va el título de la tarjeta."""
    return titulo if titulo and nombre.casefold() == "total" else nombre


def _legible(valor: Decimal | None, dato_id: int | None, excluir: frozenset[int]) -> Decimal | None:
    return None if valor is None or (dato_id is not None and dato_id in excluir) else valor


def _nacional(serie: SerieArmada, i: int) -> Decimal | None:
    return serie.referencia[i] if i < len(serie.referencia) else None


def _mayor(g: Grafica, unidad: str, excluir: frozenset[int]) -> Lectura | None:
    if not g.variantes or g.variantes[0].periodo is None:
        return None
    actual = g.variantes[0]
    periodo = actual.periodo or ""
    serie = _principal(actual.series)
    if serie is None:
        return None
    pares = [
        (i, c, v)
        for i, c in enumerate(g.categorias)
        if (v := _legible(serie.datos[i], serie.dato_ids[i], excluir)) is not None
    ]
    if not pares:
        return None
    orden = sorted(pares, key=lambda p: p[2], reverse=True)
    i1, c1, v1 = orden[0]
    valores = {"periodo": periodo, "categoria": c1, "valor": cifra(v1), "unidad": unidad}
    principal = f"Lo más alto en {periodo}: {_minuscula(c1)}, {con_unidad(v1, unidad)}"
    if len(orden) > 1:
        _, c2, v2 = orden[1]
        valores |= {"segunda": c2, "valor_segunda": cifra(v2)}
        principal += f"; en segundo lugar, {_minuscula(c2)}, {con_unidad(v2, unidad)}"
    principal += "."
    detalle: list[str] = []
    if unidad == "%" and len(g.variantes) > 1 and g.variantes[1].periodo:
        anterior = g.variantes[1]
        previa = next((s for s in anterior.series if s.nombre == serie.nombre), None)
        v0 = _legible(previa.datos[i1], previa.dato_ids[i1], excluir) if previa else None
        if v0 is not None:
            diferencia = abs(v1 - v0)
            valores |= {"periodo_anterior": anterior.periodo or "", "diferencia": cifra(diferencia)}
            if cifra(diferencia) == "0":
                detalle.append(f"Frente a {anterior.periodo}, la cifra de {_minuscula(c1)} no cambió.")
            else:
                verbo = "subió" if v1 > v0 else "bajó"
                detalle.append(
                    f"Frente a {anterior.periodo}, la cifra de {_minuscula(c1)} {verbo} "
                    f"{cifra(diferencia)} puntos."
                )
    nacional = _nacional(serie, i1)
    if nacional is not None:
        valores["nacional"] = cifra(nacional)
        detalle.append(f"La cifra nacional es {con_unidad(nacional, unidad)}.")
    return Lectura(
        periodo=periodo,
        cifra=v1,
        cifra_texto=con_unidad(v1, unidad),
        etiqueta=c1,
        principal=principal,
        texto=" ".join([principal, *detalle]),
        valores=valores,
    )


def _parte(g: Grafica, unidad: str, excluir: frozenset[int]) -> Lectura | None:
    if unidad == "%" or not g.variantes or g.variantes[0].periodo is None:
        return None
    actual = g.variantes[0]
    periodo = actual.periodo or ""
    serie = _principal(actual.series)
    if serie is None:
        return None
    pares = [(c, _legible(serie.datos[i], serie.dato_ids[i], excluir)) for i, c in enumerate(g.categorias)]
    if any(v is None for _, v in pares):
        return None
    legibles = [(c, v) for c, v in pares if v is not None]
    total = sum((v for _, v in legibles), Decimal(0))
    if total <= 0:
        return None
    orden = sorted(legibles, key=lambda p: p[1], reverse=True)
    c1, v1 = orden[0]
    p1 = v1 * 100 / total
    valores = {
        "periodo": periodo,
        "total": cifra(total),
        "categoria": c1,
        "valor": cifra(v1),
        "parte": cifra(p1),
        "unidad": unidad,
    }
    principal = (
        f"En {periodo} hay {con_unidad(total, unidad)}; el grupo mayor es {_minuscula(c1)}, {cifra(v1)} "
        f"({cifra(p1)} %)"
    )
    if len(orden) > 1:
        c2, v2 = orden[1]
        p2 = v2 * 100 / total
        valores |= {"segunda": c2, "valor_segunda": cifra(v2), "parte_segunda": cifra(p2)}
        principal += f", y le sigue {_minuscula(c2)}, {cifra(v2)} ({cifra(p2)} %)"
    principal += "."
    return Lectura(
        periodo=periodo,
        cifra=v1,
        cifra_texto=con_unidad(v1, unidad),
        etiqueta=c1,
        principal=principal,
        texto=principal,
        valores=valores,
    )


def _ultimo(g: Grafica, unidad: str, excluir: frozenset[int], titulo: str = "") -> Lectura | None:
    if len(g.variantes) != 1 or g.variantes[0].periodo is not None or not g.variantes[0].series:
        return None
    series = g.variantes[0].series
    serie = _principal(series) or series[0]
    nombre = _nombre(serie.nombre, titulo)
    puntos = [
        (i, p, v)
        for i, p in enumerate(g.categorias)
        if (v := _legible(serie.datos[i], serie.dato_ids[i], excluir)) is not None
    ]
    if not puntos:
        return None
    i1, p1, v1 = puntos[-1]
    valores = {"serie": nombre, "periodo": p1, "valor": cifra(v1), "unidad": unidad}
    principal = f"{_mayuscula(nombre)}: {con_unidad(v1, unidad)} en {p1}"
    if len(puntos) > 1:
        _, p0, v0 = puntos[-2]
        valores |= {"periodo_anterior": p0, "valor_anterior": cifra(v0)}
        principal += f", frente a {con_unidad(v0, unidad)} en {p0}"
    principal += "."
    detalle: list[str] = []
    if len(puntos) > 2:
        bajo = min(v for _, _, v in puntos)
        alto = max(v for _, _, v in puntos)
        valores |= {"desde": puntos[0][1], "minimo": cifra(bajo), "maximo": cifra(alto)}
        intervalo = f"entre {con_unidad(bajo, unidad)} y {con_unidad(alto, unidad)}"
        detalle.append(f"Desde {puntos[0][1]} se ha movido {intervalo}.")
    nacional = _nacional(serie, i1)
    if nacional is not None:
        valores["nacional"] = cifra(nacional)
        detalle.append(f"La cifra nacional en {p1} es {con_unidad(nacional, unidad)}.")
    return Lectura(
        periodo=p1,
        cifra=v1,
        cifra_texto=con_unidad(v1, unidad),
        etiqueta=nombre,
        principal=principal,
        texto=" ".join([principal, *detalle]),
        valores=valores,
    )


def _valor(g: Grafica, unidad: str, excluir: frozenset[int], titulo: str = "") -> Lectura | None:
    if not g.variantes:
        return None
    if g.variantes[0].periodo is None:  # eje por periodo: la cifra más reciente, sin comparar
        lectura = _ultimo(g, unidad, excluir, titulo)
        if lectura is None:
            return None
        principal = f"{_mayuscula(lectura.etiqueta)}: {lectura.cifra_texto} en {lectura.periodo}."
        claves = ("serie", "periodo", "valor", "unidad")
        return Lectura(
            periodo=lectura.periodo,
            cifra=lectura.cifra,
            cifra_texto=lectura.cifra_texto,
            etiqueta=lectura.etiqueta,
            principal=principal,
            texto=principal,
            valores={k: lectura.valores[k] for k in claves},
        )
    actual = g.variantes[0]
    periodo = actual.periodo or ""
    for serie in actual.series:
        for i, c in enumerate(g.categorias):
            v = _legible(serie.datos[i], serie.dato_ids[i], excluir)
            if v is None:
                continue
            etiqueta = _nombre(serie.nombre if len(g.categorias) == 1 else c, titulo)
            valores = {"serie": etiqueta, "categoria": c, "periodo": periodo, "valor": cifra(v)}
            valores["unidad"] = unidad
            principal = f"{_mayuscula(etiqueta)}: {con_unidad(v, unidad)} en {periodo}."
            detalle = []
            nacional = _nacional(serie, i)
            if nacional is not None:
                valores["nacional"] = cifra(nacional)
                detalle.append(f"La cifra nacional es {con_unidad(nacional, unidad)}.")
            return Lectura(
                periodo=periodo,
                cifra=v,
                cifra_texto=con_unidad(v, unidad),
                etiqueta=etiqueta,
                principal=principal,
                texto=" ".join([principal, *detalle]),
                valores=valores,
            )
    return None


def leer_tarjeta(
    plantilla: str, grafica: Grafica, unidad: str, excluir: Iterable[int] = (), titulo: str = ""
) -> Lectura | None:
    """La lectura de una tarjeta, o `None` si no tiene plantilla o no hay cifra que leer.

    `excluir`: los datos que no se leen (los de precisión baja). `titulo`: el de la tarjeta, para nombrar
    una serie llamada «Total»."""
    fuera = frozenset(excluir)
    if plantilla == "mayor":
        return _mayor(grafica, unidad, fuera)
    if plantilla == "ultimo":
        return _ultimo(grafica, unidad, fuera, titulo)
    if plantilla == "valor":
        return _valor(grafica, unidad, fuera, titulo)
    if plantilla == "parte":
        return _parte(grafica, unidad, fuera)
    return None


def resumir(lecturas: Sequence[Lectura]) -> Resumen | None:
    """El resumen de un tema: las oraciones principales de sus tarjetas, en el orden de la semilla."""
    if not lecturas:
        return None
    valores: dict[str, str] = {}
    for n, lectura in enumerate(lecturas, start=1):
        valores |= {f"{n}.{k}": v for k, v in lectura.valores.items()}
    return Resumen(
        periodo="; ".join(dict.fromkeys(lectura.periodo for lectura in lecturas)),
        texto=" ".join(lectura.principal for lectura in lecturas),
        valores=valores,
    )
