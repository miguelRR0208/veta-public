"""Primer grupo de reglas RT-18: cada regla devuelve incidencias con su acción y su alcance (D-04, D-05).

- Acción: `detener` (no pasa), `marcar` (pasa con una marca de calidad, D-38) o `avisar` (pasa y avisa).
- Alcance: `valor`, `registro` o `archivo`. Detener con alcance archivo detiene toda la carga; con alcance
  registro o valor, solo esa fila va a la cuarentena.

La acción de cada regla se puede configurar por conjunto, salvo la de datos personales, que siempre detiene
(R1, R4). Ninguna incidencia de datos personales lleva contenido.

Cambiar una regla obliga a subir `VERSION_REGLAS`: la carga es idempotente por huella más versión de reglas,
y reprocesar desde bronce con la versión nueva es como se corrige (Plan, linaje y versiones).
"""

from collections import Counter
from collections.abc import Collection, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum

from veta.compartido.calidad import UMBRAL_CV_PRECISION_BAJA

from .ficha import FichaIncompleta, FichaVersion, validar_ficha
from .filtro import ResultadoFiltro
from .valores import Lectura

VERSION_REGLAS = "rt18-2026.11.3"  # 6 nov, E6: cambio brusco, ruptura metodológica y cambio de formato

VALOR_ILEGIBLE = "valor_ilegible"
COLUMNA_FALTANTE = "columna_faltante"
CLAVE_INEXISTENTE = "clave_inexistente"
TERRITORIO = "territorio_faltante_o_duplicado"
VALOR_IMPOSIBLE = "valor_imposible"
FICHA_FALTANTE = "ficha_faltante"
PRECISION_BAJA = "precision_baja"
CAMPO_PERSONAL = "padron_o_campo_personal"
CONJUNTO_NO_PERMITIDO = "conjunto_no_permitido"
VALOR_FUERA_CATALOGO = "valor_fuera_catalogo"
FORMATO_NO_ADMITIDO = "formato_no_admitido"
PROYECCION_INESPERADA = "proyeccion_inesperada"
DATO_RESERVADO = "dato_reservado"
SUMA_FUERA_TOLERANCIA = "suma_fuera_tolerancia"
REGISTRO_DUPLICADO = "registro_duplicado"
IDENTIFICADOR_REPETIDO = "identificador_repetido"  # marca (D-38)
CAMBIO_BRUSCO = "cambio_brusco"
RUPTURA = "ruptura_metodologica"
CAMBIO_FORMATO = "cambio_formato"
FUENTE_RETRASADA = "fuente_retrasada"
PRELIMINAR = "preliminar"  # regla y marca (D-04, D-38); E13, sesión 4

REGLAS: tuple[str, ...] = (
    CAMBIO_BRUSCO,
    RUPTURA,
    CAMBIO_FORMATO,
    FUENTE_RETRASADA,
    VALOR_FUERA_CATALOGO,
    FORMATO_NO_ADMITIDO,
    PROYECCION_INESPERADA,
    DATO_RESERVADO,
    SUMA_FUERA_TOLERANCIA,
    REGISTRO_DUPLICADO,
    VALOR_ILEGIBLE,
    COLUMNA_FALTANTE,
    CLAVE_INEXISTENTE,
    TERRITORIO,
    VALOR_IMPOSIBLE,
    FICHA_FALTANTE,
    PRECISION_BAJA,
    CAMPO_PERSONAL,
    CONJUNTO_NO_PERMITIDO,
    PRELIMINAR,
)

UMBRAL_CV = UMBRAL_CV_PRECISION_BAJA
MARCA_CUESTIONADO = "cuestionado"


class Accion(Enum):
    DETENER = "detener"
    MARCAR = "marcar"
    AVISAR = "avisar"


class Alcance(Enum):
    VALOR = "valor"
    REGISTRO = "registro"
    ARCHIVO = "archivo"


@dataclass(frozen=True)
class Incidencia:
    regla: str
    accion: Accion
    alcance: Alcance
    fila: int | None
    columna: str | None
    valor_leido: str | None
    detalle: str
    umbral: str | None
    marca: str | None


def _incidencia(
    regla: str,
    accion: Accion,
    alcance: Alcance,
    detalle: str,
    *,
    fila: int | None = None,
    columna: str | None = None,
    valor_leido: str | None = None,
    umbral: str | None = None,
    marca: str = MARCA_CUESTIONADO,
) -> Incidencia:
    return Incidencia(
        regla=regla,
        accion=accion,
        alcance=alcance,
        fila=fila,
        columna=columna,
        valor_leido=valor_leido,
        detalle=detalle,
        umbral=umbral,
        marca=marca if accion is Accion.MARCAR else None,
    )


def regla_valor_ilegible(
    fila: int, columna: str, texto: str | None, lectura: Lectura, *, accion: Accion = Accion.DETENER
) -> list[Incidencia]:
    if lectura.legible:
        return []
    return [
        _incidencia(
            VALOR_ILEGIBLE,
            accion,
            Alcance.REGISTRO,
            f"«{texto}» no se puede leer como número sin adivinar",
            fila=fila,
            columna=columna,
            valor_leido=texto,
        )
    ]


def regla_columnas_faltantes(
    esperadas: Sequence[str], presentes: Collection[str], *, accion: Accion = Accion.DETENER
) -> list[Incidencia]:
    return [
        _incidencia(COLUMNA_FALTANTE, accion, Alcance.ARCHIVO, f"Falta la columna «{c}»", columna=c)
        for c in esperadas
        if c not in presentes
    ]


def regla_claves_inexistentes(
    claves: Iterable[tuple[int, str]], catalogo: Collection[str], *, accion: Accion = Accion.DETENER
) -> list[Incidencia]:
    return [
        _incidencia(
            CLAVE_INEXISTENTE,
            accion,
            Alcance.REGISTRO,
            f"La clave «{clave}» no existe en el catálogo territorial",
            fila=fila,
            valor_leido=clave,
        )
        for fila, clave in claves
        if clave not in catalogo
    ]


def regla_territorios(
    claves: Iterable[tuple[int, str]], esperados: Collection[str], *, accion: Accion = Accion.DETENER
) -> list[Incidencia]:
    """El universo debe venir completo y sin repetir (RT-03): una incidencia que resume el archivo."""
    vistas: dict[str, int] = {}
    for _, clave in claves:
        vistas[clave] = vistas.get(clave, 0) + 1
    faltantes = sorted(set(esperados) - set(vistas))
    duplicados = sorted(c for c, n in vistas.items() if n > 1)
    if not faltantes and not duplicados:
        return []
    partes = []
    if faltantes:
        partes.append(f"faltan {len(faltantes)}: {', '.join(faltantes)}")
    if duplicados:
        partes.append(f"duplicados {len(duplicados)}: {', '.join(duplicados)}")
    return [_incidencia(TERRITORIO, accion, Alcance.ARCHIVO, "Territorios " + "; ".join(partes))]


def regla_registros_duplicados(
    claves: Iterable[tuple[int, str] | tuple[int, str, Hashable]], *, accion: Accion = Accion.DETENER
) -> list[Incidencia]:
    """Un registro que aparece dos veces (por ejemplo, la misma casilla) detiene todas sus copias, no el
    archivo: no se sabe cuál es la buena (E3, 4 nov).

    Si cada clave trae su contenido (tercer elemento), solo se detienen las copias idénticas. Las filas con
    el mismo identificador y contenido distinto son registros distintos mal identificados por la fuente
    (Fresnillo 2021, sección 194: la Extraordinaria 1 y sus contiguas con el mismo número, cada una con sus
    votos y su lista nominal): pasan con la marca `identificador_repetido` (decisión del 4 nov, sesión 3)."""
    # Sin contenido, cada fila repetida cuenta como copia (comportamiento original).
    filas_por_clave: dict[str, list[tuple[int, Hashable, bool]]] = {}
    for fila, clave, *resto in claves:
        filas_por_clave.setdefault(clave, []).append((fila, resto[0] if resto else None, bool(resto)))
    incidencias: list[Incidencia] = []
    for clave, filas in filas_por_clave.items():
        if len(filas) < 2:
            continue
        numeros = ", ".join(str(f) for f, _, _ in filas)
        veces = Counter(c for _, c, _ in filas)
        for fila, contenido, con_contenido in filas:
            if not con_contenido or veces[contenido] > 1:
                detalle = f"«{clave}» aparece {len(filas)} veces (filas {numeros}); esta fila es una copia"
                incidencias.append(
                    _incidencia(
                        REGISTRO_DUPLICADO, accion, Alcance.REGISTRO, detalle, fila=fila, valor_leido=clave
                    )
                )
            else:
                detalle = (
                    f"«{clave}» aparece {len(filas)} veces (filas {numeros}) con contenido distinto: "
                    "es otro registro mal identificado por la fuente; pasa con marca"
                )
                incidencias.append(
                    _incidencia(
                        REGISTRO_DUPLICADO,
                        Accion.MARCAR,
                        Alcance.REGISTRO,
                        detalle,
                        fila=fila,
                        valor_leido=clave,
                        marca=IDENTIFICADOR_REPETIDO,
                    )
                )
    return incidencias


def regla_suma_fuera_tolerancia(
    fila: int,
    columna: str,
    partes: int,
    total: int,
    *,
    tolerancia: int = 0,
    accion: Accion = Accion.MARCAR,
) -> list[Incidencia]:
    """Las partes no suman el total publicado: pasa con la marca `suma_fuera_tolerancia` y se conserva el
    total publicado (tolerancia exacta por omisión)."""
    if abs(partes - total) <= tolerancia:
        return []
    return [
        _incidencia(
            SUMA_FUERA_TOLERANCIA,
            accion,
            Alcance.REGISTRO,
            f"Las partes suman {partes} y «{columna}» dice {total} (diferencia {partes - total})",
            fila=fila,
            columna=columna,
            valor_leido=str(total),
            umbral=str(tolerancia),
            marca=SUMA_FUERA_TOLERANCIA,
        )
    ]


def _rango(minimo: Decimal | None, maximo: Decimal | None) -> str:
    if minimo is not None and maximo is not None:
        return f"{minimo} a {maximo}"
    if minimo is not None:
        return f"≥ {minimo}"
    return f"≤ {maximo}"


def regla_valor_imposible(
    fila: int,
    columna: str,
    valor: Decimal | None,
    minimo: Decimal | None,
    maximo: Decimal | None,
    *,
    accion: Accion = Accion.DETENER,
) -> list[Incidencia]:
    if valor is None:
        return []
    if (minimo is None or valor >= minimo) and (maximo is None or valor <= maximo):
        return []
    rango = _rango(minimo, maximo)
    return [
        _incidencia(
            VALOR_IMPOSIBLE,
            accion,
            Alcance.REGISTRO,
            f"{valor} en «{columna}» está fuera del rango {rango}",
            fila=fila,
            columna=columna,
            valor_leido=str(valor),
            umbral=rango,
        )
    ]


def regla_ficha(
    datos: Mapping[str, object], *, accion: Accion = Accion.DETENER
) -> tuple[FichaVersion | None, list[Incidencia]]:
    try:
        return validar_ficha(datos), []
    except FichaIncompleta as error:
        return None, [
            _incidencia(FICHA_FALTANTE, accion, Alcance.ARCHIVO, f"La ficha no trae «{c}»", columna=c)
            for c in error.faltantes
        ]
    except ValueError as error:
        campo = str(error).split(":", 1)[0]
        return None, [_incidencia(FICHA_FALTANTE, accion, Alcance.ARCHIVO, str(error), columna=campo)]


def regla_campos_personales(resultado: ResultadoFiltro) -> list[Incidencia]:
    """Traduce el filtro RT-13 a incidencias. Siempre detiene el archivo; nunca lleva contenido."""
    return [
        _incidencia(m.regla, Accion.DETENER, Alcance.ARCHIVO, m.detalle, columna=m.columna)
        for m in resultado.motivos
    ]


def regla_precision_baja(
    fila: int,
    columna: str,
    cv: Decimal | None,
    *,
    umbral: Decimal = UMBRAL_CV,
    accion: Accion = Accion.MARCAR,
) -> list[Incidencia]:
    """CV de 30% o más: el valor pasa con marca y nunca se oculta (criterio de E1)."""
    if cv is None or cv < umbral:
        return []
    return [
        _incidencia(
            PRECISION_BAJA,
            accion,
            Alcance.VALOR,
            f"Coeficiente de variación de {cv}%: úsese con reserva",
            fila=fila,
            columna=columna,
            valor_leido=str(cv),
            umbral=str(umbral),
            marca=PRECISION_BAJA,
        )
    ]


def regla_preliminar(fila: int, columna: str, detalle: str) -> list[Incidencia]:
    """La fuente publica la cifra como preliminar (la revisará después): pasa con la marca `preliminar`, que
    viaja hasta la pantalla, y nunca se oculta (E13, sesión 4: EFIPEM y PIBE del INEGI)."""
    return [
        _incidencia(
            PRELIMINAR,
            Accion.MARCAR,
            Alcance.VALOR,
            detalle,
            fila=fila,
            columna=columna,
            marca=PRELIMINAR,
        )
    ]


UMBRAL_CAMBIO_BRUSCO = Decimal(100)  # por ciento; valor por defecto, configurable por conjunto
BASE_MINIMA_CAMBIO = Decimal(10)  # por debajo de esta magnitud no se compara (conteos chicos)


def cambio_relativo(anterior: Decimal, nuevo: Decimal) -> Decimal | None:
    """Cambio relativo simétrico en por ciento: (mayor / menor − 1) × 100, igual al subir que al bajar.

    `None` = cambio sin medida: de cero a otro valor o con cambio de signo.
    """
    if anterior == nuevo:
        return Decimal(0)
    if anterior == 0 or nuevo == 0 or (anterior < 0) != (nuevo < 0):
        return None
    mayor, menor = max(abs(anterior), abs(nuevo)), min(abs(anterior), abs(nuevo))
    return (mayor / menor - 1) * 100


def regla_cambio_brusco(
    anterior: Mapping[tuple[str, str], Decimal],
    nuevo: Mapping[tuple[str, str], Decimal],
    fila_de: Mapping[str, int],
    *,
    umbral: Decimal = UMBRAL_CAMBIO_BRUSCO,
    base_minima: Decimal = BASE_MINIMA_CAMBIO,
    accion: Accion = Accion.MARCAR,
) -> list[Incidencia]:
    """Cambio brusco contra la versión anterior (RT-18): pasa con marca; nunca corrige el valor.

    Las llaves son (cvegeo, variable). Solo se comparan los pares que existen en las dos versiones y cuya
    magnitud mayor llega a la base mínima.
    """
    incidencias = []
    for (cvegeo, variable), valor in sorted(nuevo.items()):
        previo = anterior.get((cvegeo, variable))
        if previo is None or cvegeo not in fila_de or max(abs(previo), abs(valor)) < base_minima:
            continue
        cambio = cambio_relativo(previo, valor)
        if cambio is not None and cambio < umbral:
            continue
        medida = "sin medida" if cambio is None else f"{cambio.quantize(Decimal('0.1'))}%"
        incidencias.append(
            _incidencia(
                CAMBIO_BRUSCO,
                accion,
                Alcance.VALOR,
                f"{cvegeo}: de {previo} a {valor} contra la versión anterior (cambio {medida})",
                fila=fila_de[cvegeo],
                columna=variable,
                valor_leido=str(valor),
                umbral=f"{umbral}% (base mínima {base_minima})",
                marca=CAMBIO_BRUSCO,
            )
        )
    return incidencias


def ruptura_entre(anterior: date | None, nueva: date | None, rupturas: Iterable[date]) -> date | None:
    """La ruptura declarada que cae entre dos fechas de corte (anterior < ruptura ≤ nueva), si la hay."""
    if anterior is None or nueva is None:
        return None
    dentro = [r for r in rupturas if anterior < r <= nueva]
    return max(dentro) if dentro else None


def regla_ruptura(filas: Iterable[int], ruptura: date) -> list[Incidencia]:
    """Ruptura metodológica declarada en el conjunto (RT-18, P-06): cada fila pasa con marca y no se compara
    con lo anterior a la ruptura."""
    return [
        _incidencia(
            RUPTURA,
            Accion.MARCAR,
            Alcance.REGISTRO,
            f"Nueva metodología desde {ruptura.isoformat()}: no se compara con lo anterior",
            fila=fila,
            umbral=ruptura.isoformat(),
            marca=RUPTURA,
        )
        for fila in filas
    ]


def regla_cambio_formato(anteriores: Sequence[str], nuevas: Sequence[str]) -> list[Incidencia]:
    """Las columnas cambiaron contra la versión anterior: se avisa al operador (que decide si es ruptura)."""
    faltan = [c for c in anteriores if c not in set(nuevas)]
    sobran = [c for c in nuevas if c not in set(anteriores)]
    if not faltan and not sobran:
        return []
    partes = []
    if faltan:
        partes.append("ya no trae " + ", ".join(faltan[:20]))
    if sobran:
        partes.append("trae nuevas " + ", ".join(sobran[:20]))
    return [
        _incidencia(
            CAMBIO_FORMATO,
            Accion.AVISAR,
            Alcance.ARCHIVO,
            "Cambio de formato contra la versión anterior: " + "; ".join(partes),
        )
    ]


@dataclass(frozen=True)
class Veredicto:
    archivo_detenido: bool
    filas_detenidas: frozenset[int]
    marcas: dict[tuple[int | None, str | None], tuple[str, ...]]
    avisos: tuple[Incidencia, ...]


def resumir(incidencias: Iterable[Incidencia]) -> Veredicto:
    archivo_detenido = False
    filas: set[int] = set()
    marcas: dict[tuple[int | None, str | None], list[str]] = {}
    avisos: list[Incidencia] = []
    for i in incidencias:
        if i.accion is Accion.DETENER:
            if i.alcance is Alcance.ARCHIVO or i.fila is None:
                archivo_detenido = True
            else:
                filas.add(i.fila)
        elif i.accion is Accion.MARCAR and i.marca:
            propias = marcas.setdefault((i.fila, i.columna), [])
            if i.marca not in propias:
                propias.append(i.marca)
        elif i.accion is Accion.AVISAR:
            avisos.append(i)
    return Veredicto(
        archivo_detenido=archivo_detenido,
        filas_detenidas=frozenset(filas),
        marcas={llave: tuple(valor) for llave, valor in marcas.items()},
        avisos=tuple(avisos),
    )
