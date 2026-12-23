"""Consultas del mapa y la ficha (UI-03, UI-04; RF-M1-01, RF-M1-02, RF-M1-03, RF-M1-09, RF-M1-10).

Arman lo que la API entrega a partir del puerto de lectura: búsqueda de territorios, catálogo de indicadores
en el orden de la campaña, mapa municipal con su leyenda, ficha por ámbitos y el linaje de un dato. Nada se
calcula aquí que no venga de los datos: los lugares y diferencias salen de `lectura`; la leyenda, de los
valores del propio mapa.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from veta.ingesta.aplicacion.consultas import LectorLinaje, LinajeVersion
from veta.territorial.dominio.claves import normalizar_nombre
from veta.territorial.dominio.leyenda import Leyenda, clase_de, cortes_cuantiles
from veta.territorial.dominio.orden import ordenar_ambitos
from veta.territorial.puertos.lectura import (
    AmbitoLeido,
    CifraLeida,
    GeometriaLeida,
    IndicadorLeido,
    LectorLectura,
    TerritorioDetalle,
    TerritorioResumen,
)

LIMITE_BUSQUEDA = 20
LARGO_MAXIMO = 100
ID_MAXIMO = 2**63 - 1  # bigint de PostgreSQL
NIVELES_DE_DETALLE = (1, 2)


class NoEncontrado(LookupError):
    """El territorio, el indicador o el dato pedido no existe."""


def _texto_valido(texto: str) -> bool:
    return 0 < len(texto) <= LARGO_MAXIMO and "\x00" not in texto


def _es_clave(texto: str) -> bool:
    return texto.isascii() and texto.isdigit()


# --------------------------------------------------------------------------------------------- búsqueda


def buscar_territorios(texto: str, lector: LectorLectura) -> list[TerritorioResumen]:
    """Por nombre (sin acentos ni mayúsculas) o por clave INEGI; vacío si el texto no sirve para buscar."""
    limpio = texto.strip()
    if not _texto_valido(limpio):
        return []
    if _es_clave(limpio):
        return lector.buscar_territorios(None, limpio, LIMITE_BUSQUEDA)
    nombre = normalizar_nombre(limpio)
    return lector.buscar_territorios(nombre, None, LIMITE_BUSQUEDA) if nombre else []


# -------------------------------------------------------------------------------------- indicadores


@dataclass(frozen=True)
class IndicadorEnMenu:
    indicador: IndicadorLeido
    en_mapa: bool
    por_defecto: bool


@dataclass(frozen=True)
class TemaEnMenu:
    clave: str
    nombre: str
    indicadores: list[IndicadorEnMenu]


@dataclass(frozen=True)
class AmbitoEnMenu:
    ambito: AmbitoLeido
    temas: list[TemaEnMenu]


def _ambitos_visibles(campana_id: int | None, lector: LectorLectura) -> list[AmbitoLeido]:
    ambitos = {a.clave: a for a in lector.ambitos()}
    configuracion = lector.configuracion_ambitos(campana_id) if campana_id is not None else []
    return [ambitos[clave] for clave in ordenar_ambitos(list(ambitos), configuracion)]


def _por_tema[T](
    elementos: Sequence[tuple[IndicadorLeido, T]],
) -> dict[str, dict[str, tuple[str, list[T]]]]:
    """Agrupa por ámbito y tema, conservando el orden en que llegan."""
    grupos: dict[str, dict[str, tuple[str, list[T]]]] = {}
    for indicador, elemento in elementos:
        temas = grupos.setdefault(indicador.ambito, {})
        temas.setdefault(indicador.tema, (indicador.tema_nombre, []))[1].append(elemento)
    return grupos


def catalogo_de_indicadores(campana_id: int | None, lector: LectorLectura) -> list[AmbitoEnMenu]:
    """Ámbitos → temas → indicadores, en el orden de la campaña.

    Si la campaña eligió indicadores para el mapa, solo esos van al mapa y el que marcó abre por omisión.
    Si no eligió, van al mapa los que tienen datos y abre el primero de ellos en el orden mostrado.
    """
    ambitos = _ambitos_visibles(campana_id, lector)
    visibles = {a.clave for a in ambitos}
    indicadores = [i for i in lector.indicadores() if i.ambito in visibles]
    elegidos = lector.indicadores_mapa(campana_id) if campana_id is not None else []
    en_mapa = {e.clave for e in elegidos} if elegidos else {i.clave for i in indicadores if i.con_datos}
    posicion = {a.clave: n for n, a in enumerate(ambitos)}
    indicadores.sort(key=lambda i: posicion[i.ambito])  # estable: conserva tema y clave dentro del ámbito
    claves = {i.clave for i in indicadores}
    por_defecto = next((e.clave for e in elegidos if e.por_defecto and e.clave in claves), None)
    if por_defecto is None:
        por_defecto = next((i.clave for i in indicadores if i.clave in en_mapa and i.con_datos), None)
    grupos = _por_tema(
        [
            (i, IndicadorEnMenu(i, en_mapa=i.clave in en_mapa, por_defecto=i.clave == por_defecto))
            for i in indicadores
        ]
    )
    return [
        AmbitoEnMenu(
            ambito=a,
            temas=[
                TemaEnMenu(clave, nombre, lista) for clave, (nombre, lista) in grupos.get(a.clave, {}).items()
            ],
        )
        for a in ambitos
    ]


def _indicador(clave: str, lector: LectorLectura) -> IndicadorLeido:
    if _texto_valido(clave):
        for indicador in lector.indicadores():
            if indicador.clave == clave:
                return indicador
    raise NoEncontrado(f"No existe el indicador «{clave[:LARGO_MAXIMO]}»")


# --------------------------------------------------------------------------------------------- mapa


@dataclass(frozen=True)
class MunicipioEnMapa:
    cvegeo: str
    nombre: str
    geojson: str
    cifra: CifraLeida | None
    clase: int | None


@dataclass(frozen=True)
class Mapa:
    indicador: IndicadorLeido
    municipios: list[MunicipioEnMapa]
    leyenda: Leyenda
    periodo: str | None = None
    fuente: str | None = None
    fecha_corte: date | None = None
    fecha_publicacion: date | None = None
    valor_estatal: Decimal | None = None
    metodologia_version: str | None = None
    metodologia_nota: str | None = None
    marcas: dict[str, str] = field(default_factory=dict)


def mapa_municipal(clave: str, nivel_detalle: int, lector: LectorLectura) -> Mapa:
    """Todos los municipios con su geometría y, si la hay, la cifra del periodo más reciente del indicador."""
    if nivel_detalle not in NIVELES_DE_DETALLE:
        raise ValueError(f"Nivel de detalle {nivel_detalle}: se espera uno de {NIVELES_DE_DETALLE}")
    indicador = _indicador(clave, lector)
    cifras = {c.cvegeo: c for c in lector.cifras_de_indicador(indicador.clave, "municipio")}
    leyenda = cortes_cuantiles(c.valor for c in cifras.values())
    municipios = []
    for g in lector.geometrias("municipio", nivel_detalle):
        cifra = cifras.get(g.cvegeo)
        clase = clase_de(cifra.valor, leyenda) if cifra is not None else None
        municipios.append(MunicipioEnMapa(g.cvegeo, g.nombre, g.geojson, cifra, clase))
    muestra = next(iter(cifras.values()), None)
    if muestra is None:
        return Mapa(indicador=indicador, municipios=municipios, leyenda=leyenda)
    presentes = sorted({m for c in cifras.values() for m in c.marcas})
    nombres = lector.nombres_de_marcas() if presentes else {}
    return Mapa(
        indicador=indicador,
        municipios=municipios,
        leyenda=leyenda,
        periodo=muestra.periodo,
        fuente=muestra.fuente,
        fecha_corte=muestra.fecha_corte,
        fecha_publicacion=muestra.fecha_publicacion,
        valor_estatal=muestra.valor_estatal,
        metodologia_version=muestra.metodologia_version,
        metodologia_nota=muestra.metodologia_nota,
        marcas={m: nombres.get(m, m) for m in presentes},
    )


@dataclass(frozen=True)
class Contorno:
    """Entidades y municipios sin ningún indicador: lo que el mapa dibuja antes de elegir uno (C-02)."""

    entidades: list[GeometriaLeida]
    municipios: list[GeometriaLeida]


def contorno_territorial(nivel_detalle: int, lector: LectorLectura) -> Contorno:
    if nivel_detalle not in NIVELES_DE_DETALLE:
        raise ValueError(f"Nivel de detalle {nivel_detalle}: se espera uno de {NIVELES_DE_DETALLE}")
    return Contorno(
        lector.geometrias("entidad", nivel_detalle), lector.geometrias("municipio", nivel_detalle)
    )


# -------------------------------------------------------------------------------------------- ficha


@dataclass(frozen=True)
class CifraEnFicha:
    indicador: IndicadorLeido
    cifra: CifraLeida


@dataclass(frozen=True)
class SinDatoEnFicha:
    """Un indicador V1 sin cifra municipal: se muestra con su motivo, nunca se oculta el hueco
    (E7, Sesión 2; criterio del plan: ningún hueco oculto). El nombre y el ámbito vienen de la
    semilla `sin_dato_municipal.csv`, porque estos indicadores no están en `oro.indicador`."""

    indicador: str
    nombre: str
    motivo: str
    presentacion: str


@dataclass(frozen=True)
class TemaEnFicha:
    clave: str
    nombre: str
    cifras: list[CifraEnFicha]


@dataclass(frozen=True)
class AmbitoEnFicha:
    ambito: AmbitoLeido
    temas: list[TemaEnFicha]
    sin_dato: list[SinDatoEnFicha] = field(default_factory=list)


@dataclass(frozen=True)
class Ficha:
    territorio: TerritorioDetalle
    ambitos: list[AmbitoEnFicha]
    marcas: dict[str, str]
    distribuciones: dict[str, list[Decimal]] = field(default_factory=dict)


def _territorio(cvegeo: str, lector: LectorLectura) -> TerritorioDetalle:
    territorio = lector.territorio(cvegeo) if _es_clave(cvegeo) and len(cvegeo) in (2, 5) else None
    if territorio is None:
        raise NoEncontrado(f"No hay ficha para «{cvegeo[:LARGO_MAXIMO]}»")
    return territorio


def ficha(
    cvegeo: str,
    campana_id: int | None,
    lector: LectorLectura,
    sin_dato: Sequence[Mapping[str, str]] = (),
) -> Ficha:
    """Las cifras más recientes del territorio por ámbito y tema; solo los ámbitos visibles con cifras
    o con indicadores sin dato.

    `sin_dato` son las filas de la semilla `sin_dato_municipal.csv` (las lee el adaptador que llama):
    un indicador sin cifra en un municipio aparece como «sin dato municipal» con su motivo, o como
    dato estatal cuando solo existe a ese nivel (Q10). En la ficha de la entidad no hay huecos
    municipales que mostrar, así que la semilla no se aplica.
    """
    territorio = _territorio(cvegeo, lector)
    indicadores = {i.clave: i for i in lector.indicadores()}
    cifras = [c for c in lector.cifras_de_territorio(cvegeo) if c.indicador in indicadores]
    pares = [(indicadores[c.indicador], CifraEnFicha(indicadores[c.indicador], c)) for c in cifras]
    pares.sort(key=lambda par: (par[0].tema, par[0].clave))
    grupos = _por_tema(pares)
    con_cifra = {c.indicador for c in cifras}
    huecos: dict[str, list[SinDatoEnFicha]] = {}
    if len(cvegeo) == 5:
        for fila in sin_dato:
            if fila["indicador"] in con_cifra:
                continue
            huecos.setdefault(fila["ambito"], []).append(
                SinDatoEnFicha(
                    indicador=fila["indicador"],
                    nombre=fila["nombre"],
                    motivo=fila["motivo"],
                    presentacion=fila["presentacion"],
                )
            )
    return Ficha(
        territorio=territorio,
        ambitos=[
            AmbitoEnFicha(
                ambito=a,
                temas=[
                    TemaEnFicha(clave, nombre, lista)
                    for clave, (nombre, lista) in grupos.get(a.clave, {}).items()
                ],
                sin_dato=huecos.get(a.clave, []),
            )
            for a in _ambitos_visibles(campana_id, lector)
            if a.clave in grupos or a.clave in huecos
        ],
        marcas=lector.nombres_de_marcas(),
        distribuciones=lector.distribuciones(cvegeo),
    )


# --------------------------------------------------------------------------------------------- dato


@dataclass(frozen=True)
class Dato:
    cifra: CifraLeida
    indicador: IndicadorLeido
    territorio: TerritorioDetalle
    linaje: LinajeVersion | None
    marcas: dict[str, str]


def dato(valor_id: int, lector: LectorLectura, lector_linaje: LectorLinaje) -> Dato:
    """De dónde sale una cifra: indicador, territorio, metodología, fuente, licencia, archivo y fechas."""
    cifra = lector.cifra(valor_id) if 0 < valor_id <= ID_MAXIMO else None
    if cifra is None:
        raise NoEncontrado(f"No existe el dato {valor_id}")
    return Dato(
        cifra=cifra,
        indicador=_indicador(cifra.indicador, lector),
        territorio=_territorio(cifra.cvegeo, lector),
        linaje=lector_linaje.linaje_de_version(cifra.version_id),
        marcas=lector.nombres_de_marcas(),
    )
