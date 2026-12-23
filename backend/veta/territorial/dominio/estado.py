"""«Mi estado» (UI-15; RF-M1-15; ADR-043): estructura de la pantalla y reglas puras de sus series.

La pantalla muestra a la entidad por temas, subtemas y tarjetas. Cada tarjeta declara qué variables del
registro canónico (IC-14) dibuja y en qué eje: por **categoría** (una variable por categoría y serie; cada
periodo es una variante que el usuario elige) o por **periodo** (una variable por serie; las categorías son
los periodos). Aquí no se calcula ninguna cifra: solo se acomodan las que ya están en oro.

Reglas (R11):
- Un dato que falta es nulo, nunca cero.
- Una serie de tiempo no cruza una ruptura de metodología: se corta y se dice.
- No se mezclan periodos de distinto tipo (un trimestre junto a un año, un acumulado junto a años cerrados):
  manda el tipo del periodo más reciente. Nunca se suman periodos.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

TIPOS = (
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
)
EJES = ("categoria", "periodo")
COLORES = ("tema", "concepto", "categorias", "ordinal", "sexo")
NIVELES = ("estado", "municipio")  # «solo estatal» o «existe por municipio»
CENTROS = ("mayor", "total")  # qué cifra va al centro de una dona
ALTOS: dict[str, int | None] = {"normal": 300, "alto": 400, "muy_alto": 460, "auto": None}
ANCHO_MINIMO, ANCHO_MAXIMO = 3, 12  # columnas de la rejilla de 12
AUTOMATICAS = ("medidor", "cuadricula", "segmentos")  # se dibujan con HTML: su alto lo da el contenido

NOTA_RUPTURA = "La serie empieza en {periodo}: antes cambió la metodología y las cifras no son comparables."
NOTA_TIPOS = "Se omiten periodos de otro tipo ({omitidos}): no se mezclan con los de tipo «{tipo}»."
# E13, sesión 4: la marca `preliminar` va por tarjeta; la nota dice de qué periodos es (decisión del usuario).
PRELIMINAR = "preliminar"
NOTA_PRELIMINAR = "Cifras preliminares de la fuente: {periodos}."


class EstructuraInvalida(ValueError):
    """La semilla de la pantalla declara algo que no se puede dibujar."""


@dataclass(frozen=True)
class DefinicionSerie:
    """Una fila de la semilla: qué variable va en qué serie y categoría de una tarjeta."""

    serie: str
    categoria: str  # vacío cuando el eje de la tarjeta es el periodo
    indicador: str


@dataclass(frozen=True)
class Punto:
    """Una cifra de oro para la entidad (una fila de `lectura.indicador_territorio`)."""

    indicador: str
    periodo: str
    inicio: date
    fin: date
    valor: Decimal | None
    dato_id: int
    marcas: tuple[str, ...]
    metodologia_id: int
    ruptura: bool
    fuente: str | None
    version_id: int
    fecha_corte: date | None


@dataclass(frozen=True)
class SerieArmada:
    nombre: str
    datos: tuple[Decimal | None, ...]
    dato_ids: tuple[int | None, ...]
    # E13, sesión 5: la cifra nacional de cada dato (misma posición), o vacío si la fuente no la publica.
    referencia: tuple[Decimal | None, ...] = ()


# indicador → etiqueta del periodo → cifra nacional (`oro.indicador_referencia`)
Referencias = Mapping[str, Mapping[str, Decimal | None]]


def _alineada(valores: Sequence[Decimal | None]) -> tuple[Decimal | None, ...]:
    """La referencia de una serie solo viaja si tiene alguna cifra: sin ella la gráfica no dibuja la marca."""
    return tuple(valores) if any(v is not None for v in valores) else ()


@dataclass(frozen=True)
class Variante:
    periodo: str | None  # nulo cuando las categorías ya son los periodos
    series: tuple[SerieArmada, ...]


@dataclass(frozen=True)
class Grafica:
    categorias: tuple[str, ...]
    variantes: tuple[Variante, ...]
    marcas: tuple[str, ...] = ()
    notas: tuple[str, ...] = ()
    fuentes: tuple[str, ...] = ()
    fecha_corte: date | None = None
    version_maxima: int | None = None

    @property
    def con_datos(self) -> bool:
        return any(d is not None for v in self.variantes for s in v.series for d in s.datos)


SIN_DATOS = Grafica(categorias=(), variantes=())


# ------------------------------------------------------------------------------------------ validación


def validar_tarjeta(
    *, clave: str, tipo: str, eje: str, color: str, alto: str, ancho: int, nivel: str, centro: str | None
) -> None:
    def falla(motivo: str) -> EstructuraInvalida:
        return EstructuraInvalida(f"tarjeta «{clave}»: {motivo}")

    if tipo not in TIPOS:
        raise falla(f"el tipo «{tipo}» no existe")
    if eje not in EJES:
        raise falla(f"el eje «{eje}» no existe")
    if color not in COLORES:
        raise falla(f"el color «{color}» no existe")
    if alto not in ALTOS:
        raise falla(f"el alto «{alto}» no existe")
    if nivel not in NIVELES:
        raise falla(f"el nivel «{nivel}» no existe")
    if not ANCHO_MINIMO <= ancho <= ANCHO_MAXIMO:
        raise falla(f"el ancho debe ir de {ANCHO_MINIMO} a {ANCHO_MAXIMO} columnas")
    if centro is not None and (tipo != "dona" or centro not in CENTROS):
        raise falla("«centro» solo aplica a una dona y vale «mayor» o «total»")
    if tipo == "dona" and centro is None:
        raise falla("una dona declara qué va al centro")
    if (tipo in AUTOMATICAS) != (alto == "auto"):
        raise falla("el alto «auto» es de las tarjetas que se dibujan sin lienzo, y solo de ellas")
    if tipo in ("lineas", "areas", "multiples") and eje != "periodo":
        raise falla("una serie de tiempo lleva el eje «periodo»")
    if tipo in ("piramide", "dona", "medidor", "cuadricula", "segmentos") and eje != "categoria":
        raise falla(f"«{tipo}» lleva el eje «categoria»")


def validar_series(clave: str, eje: str, series: Sequence[DefinicionSerie]) -> None:
    vistas: set[tuple[str, str]] = set()
    for s in series:
        if not s.serie:
            raise EstructuraInvalida(f"tarjeta «{clave}»: hay una serie sin nombre")
        if (eje == "periodo") != (s.categoria == ""):
            raise EstructuraInvalida(
                f"tarjeta «{clave}»: con el eje «{eje}» la categoría "
                + ("va vacía" if eje == "periodo" else "es obligatoria")
            )
        if (s.serie, s.categoria) in vistas:
            raise EstructuraInvalida(f"tarjeta «{clave}»: «{s.serie}» · «{s.categoria}» está repetida")
        vistas.add((s.serie, s.categoria))


# ----------------------------------------------------------------------------------------- periodos


def tipo_de_periodo(inicio: date, fin: date) -> str:
    """Por su duración: un corte (un día), un mes, un trimestre, un año u otro (acumulados, bienios…)."""
    dias = (fin - inicio).days + 1
    if dias == 1:
        return "corte"
    if 28 <= dias <= 31:
        return "mes"
    if 89 <= dias <= 92:
        return "trimestre"
    if 365 <= dias <= 366:
        return "anio"
    return "otro"


def _sin_repetir(puntos: Sequence[Punto]) -> list[Punto]:
    """Del más antiguo al más reciente; si un periodo viene con dos metodologías, queda la más nueva."""
    por_periodo: dict[str, Punto] = {}
    for p in sorted(puntos, key=lambda p: (p.inicio, p.fin, p.metodologia_id)):
        por_periodo[p.periodo] = p
    return sorted(por_periodo.values(), key=lambda p: (p.inicio, p.fin))


def cortar_en_ruptura(puntos: Sequence[Punto]) -> tuple[list[Punto], bool]:
    """Deja solo el tramo comparable más reciente. Devuelve la serie y si se cortó."""
    serie = _sin_repetir(puntos)
    corte = 0
    for i in range(1, len(serie)):
        if serie[i].ruptura and serie[i].metodologia_id != serie[i - 1].metodologia_id:
            corte = i
    return serie[corte:], corte > 0


def del_mismo_tipo(puntos: Sequence[Punto]) -> tuple[list[Punto], str | None, tuple[str, ...]]:
    """Los periodos del tipo del más reciente; además, ese tipo y las etiquetas que se dejaron fuera."""
    if not puntos:
        return [], None, ()
    tipo = tipo_de_periodo(puntos[-1].inicio, puntos[-1].fin)
    dentro = [p for p in puntos if tipo_de_periodo(p.inicio, p.fin) == tipo]
    fuera = tuple(p.periodo for p in puntos if tipo_de_periodo(p.inicio, p.fin) != tipo)
    return dentro, tipo, fuera


# ------------------------------------------------------------------------------------------- armado


def _resumen(usados: Sequence[Punto]) -> tuple[tuple[str, ...], tuple[str, ...], date | None, int | None]:
    marcas = tuple(sorted({m for p in usados for m in p.marcas}))
    fuentes = tuple(sorted({p.fuente for p in usados if p.fuente}))
    cortes = [p.fecha_corte for p in usados if p.fecha_corte is not None]
    return marcas, fuentes, max(cortes, default=None), max((p.version_id for p in usados), default=None)


def _unicos(valores: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(valores))


def _notas_de_marcas(usados: Sequence[Punto]) -> list[str]:
    """Los periodos con alguna cifra preliminar, del más antiguo al más reciente (vacío si no hay ninguna)."""
    marcados = {(p.inicio, p.fin, p.periodo) for p in usados if PRELIMINAR in p.marcas}
    if not marcados:
        return []
    periodos = _unicos([etiqueta for _, _, etiqueta in sorted(marcados)])
    return [NOTA_PRELIMINAR.format(periodos=", ".join(periodos))]


def armar_por_periodo(
    series: Sequence[DefinicionSerie],
    puntos: Mapping[str, Sequence[Punto]],
    referencias: Referencias | None = None,
) -> Grafica:
    """Las categorías son los periodos (del más antiguo al más reciente); una variable por serie."""
    notas: list[str] = []
    limpias: dict[str, dict[str, Punto]] = {}
    orden: dict[str, tuple[date, date]] = {}
    for s in series:
        tramo, cortada = cortar_en_ruptura(puntos.get(s.indicador, ()))
        tramo, tipo, fuera = del_mismo_tipo(tramo)
        if cortada and tramo:
            notas.append(NOTA_RUPTURA.format(periodo=tramo[0].periodo))
        if fuera and tipo:
            notas.append(NOTA_TIPOS.format(omitidos=", ".join(fuera), tipo=tipo))
        limpias[s.serie] = {p.periodo: p for p in tramo}
        orden.update({p.periodo: (p.inicio, p.fin) for p in tramo})
    categorias = tuple(sorted(orden, key=lambda etiqueta: orden[etiqueta]))
    if not categorias:
        return SIN_DATOS
    armadas = tuple(
        SerieArmada(
            nombre=s.serie,
            datos=tuple(limpias[s.serie][c].valor if c in limpias[s.serie] else None for c in categorias),
            dato_ids=tuple(
                limpias[s.serie][c].dato_id if c in limpias[s.serie] else None for c in categorias
            ),
            referencia=_alineada([(referencias or {}).get(s.indicador, {}).get(c) for c in categorias]),
        )
        for s in series
    )
    usados = [p for serie in limpias.values() for p in serie.values()]
    marcas, fuentes, corte, version = _resumen(usados)
    return Grafica(
        categorias=categorias,
        variantes=(Variante(periodo=None, series=armadas),),
        marcas=marcas,
        notas=_unicos([*notas, *_notas_de_marcas(usados)]),
        fuentes=fuentes,
        fecha_corte=corte,
        version_maxima=version,
    )


def armar_por_categoria(
    series: Sequence[DefinicionSerie],
    puntos: Mapping[str, Sequence[Punto]],
    referencias: Referencias | None = None,
) -> Grafica:
    """Una variable por serie y categoría; cada periodo con algún dato es una variante (la más reciente
    primero). Los periodos no se unen entre sí, así que una ruptura no corta nada: cada variante lleva su
    propia metodología."""
    categorias = _unicos([s.categoria for s in series])
    nombres = _unicos([s.serie for s in series])
    celda = {(s.serie, s.categoria): s.indicador for s in series}
    por_periodo: dict[str, dict[str, Punto]] = {}
    orden: dict[str, tuple[date, date]] = {}
    for s in series:
        for p in _sin_repetir(puntos.get(s.indicador, ())):
            por_periodo.setdefault(p.periodo, {})[s.indicador] = p
            orden[p.periodo] = (p.inicio, p.fin)
    variantes: list[Variante] = []
    usados: list[Punto] = []
    for periodo in sorted(orden, key=lambda etiqueta: orden[etiqueta], reverse=True):
        del_periodo = por_periodo[periodo]
        if all(p.valor is None for p in del_periodo.values()):
            continue
        armadas = []
        for nombre in nombres:
            fila = [del_periodo.get(celda.get((nombre, c), "")) for c in categorias]
            armadas.append(
                SerieArmada(
                    nombre=nombre,
                    datos=tuple(p.valor if p else None for p in fila),
                    dato_ids=tuple(p.dato_id if p else None for p in fila),
                    referencia=_alineada(
                        [
                            (referencias or {}).get(celda.get((nombre, c), ""), {}).get(periodo)
                            for c in categorias
                        ]
                    ),
                )
            )
        variantes.append(Variante(periodo=periodo, series=tuple(armadas)))
        usados.extend(del_periodo.values())
    if not variantes:
        return SIN_DATOS
    marcas, fuentes, corte, version = _resumen(usados)
    return Grafica(
        categorias=categorias,
        variantes=tuple(variantes),
        marcas=marcas,
        notas=_unicos(_notas_de_marcas(usados)),
        fuentes=fuentes,
        fecha_corte=corte,
        version_maxima=version,
    )


def armar(
    eje: str,
    series: Sequence[DefinicionSerie],
    puntos: Mapping[str, Sequence[Punto]],
    referencias: Referencias | None = None,
) -> Grafica:
    if not series:
        return SIN_DATOS
    if eje == "periodo":
        return armar_por_periodo(series, puntos, referencias)
    return armar_por_categoria(series, puntos, referencias)
