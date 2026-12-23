"""Lectura pura de dos fuentes que solo existen a nivel estatal (E8, sesión 3).

- **PIBE del INEGI** (F-01, I-020): del archivo de datos abiertos de una entidad
  (`conjunto_de_datos_pibe_entidad_<abreviatura><año>_p.csv`) se toman el valor agregado bruto total y el
  de la minería (SCIAN 21) **a precios corrientes** (filas «Millones de pesos|…»; decisión del 9 nov) y se
  calcula la participación de la minería, en porcentaje. Las filas «a precios de 2018» no se usan. El año
  lleva la marca del INEGI (`<R>` revisado, `<P>` preliminar), que se conserva.
- **Memoria Estadística del IMSS, cuadros I.1 y I.2** (F-03, I-099): puestos de trabajo afiliados al cierre
  de cada año. Se toma el total de la fila de la entidad en el I.1 (sin sangría; las filas con sangría son
  subdelegaciones, que no son municipios) y se controla contra el total de la misma entidad en el I.2 (puestos
  por OOAD). El desglose del I.1 no sirve de control: en 2025 su columna «permanentes» trae solo los
  permanentes urbanos (cuadro I.8) y deja fuera a los del campo (I.9), mientras que hasta 2024 traía todos
  (I.7); el total sí es completo (= I.7 + I.10 = I.2). Si un total no coincide con el I.2, la fila pasa con la
  diferencia para marcarla (RT-18), sin corregir nada.

Nada se inventa: un dato vacío o «NA» no produce fila. Las cifras esperadas de las pruebas se calculan del
archivo.
"""

import csv
import io
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

# Abreviatura de entidad en los nombres de archivo del PIBE, comprobada contra el ZIP de 2023. Se agrega una
# entidad cuando se cargue (y se compruebe) su archivo.
ABREVIATURA_PIBE = {"32": "zac"}
# Nombre de la entidad (OOAD) en el cuadro I.1 del IMSS, comprobado contra la Memoria 2025.
NOMBRE_OOAD = {"32": "Zacatecas"}

_MARCA = re.compile(r"<[^>]*>")
_ANIO = re.compile(r"^(\d{4})\s*(?:<([A-Z])>)?$")
_TOTAL = ("Millones de pesos", "B.1bV---Valor agregado bruto", "Actividad económica total")
_MINERIA = "21---Minería"


class ArchivoInvalido(ValueError):
    pass


# Precisión de una estimación de encuesta (ENCIG, ENVIPE): como la publica el INEGI, sin calcular nada. Viaja
# de plata (`plata.dato_tabular`) a oro (`oro.indicador_valor`) y a la referencia nacional.
ESTIMADORES = ("error_estandar", "cv", "limite_inferior", "limite_superior")
Estimadores = dict[str, Decimal | None]
# Clave del país en plata: la cifra nacional de una encuesta viaja con ella y se guarda en
# `oro.indicador_referencia`, nunca como territorio (decisión del usuario, E13 sesión 5).
CLAVE_NACIONAL = "00"


@dataclass(frozen=True)
class DatoAnual:
    anio: int
    variable: str
    valor: Decimal
    marca: str | None = None  # R (revisado) o P (preliminar) del PIBE
    diferencia_control: Decimal | None = None  # IMSS: total del I.1 − total del I.2, si no es cero
    # E13, sesión 5 (encuestas): precisión publicada de la estimación, con las llaves de `ESTIMADORES`.
    estimadores: Estimadores | None = None


def nombre_pibe(cve_ent: str) -> re.Pattern[str]:
    abreviatura = ABREVIATURA_PIBE.get(cve_ent)
    if abreviatura is None:
        raise ArchivoInvalido(f"Sin abreviatura del PIBE para la entidad {cve_ent}: agrégala y compruébala")
    return re.compile(rf"conjunto_de_datos_pibe_entidad_{abreviatura}\d{{4}}_p\.csv$")


def _partes(descriptor: str) -> tuple[str, ...]:
    return tuple(p.strip() for p in _MARCA.sub("", descriptor).split("|"))


def _numero(texto: str) -> Decimal | None:
    t = (texto or "").strip()
    if not t or t.upper() == "NA":
        return None
    try:
        return Decimal(t)
    except InvalidOperation as error:
        raise ArchivoInvalido(f"Valor que no es número: «{t}»") from error


def leer_pibe(texto: str) -> list[DatoAnual]:
    filas = list(csv.reader(io.StringIO(texto)))
    if not filas or filas[0][0].strip() != "Descriptores":
        raise ArchivoInvalido("El archivo del PIBE no empieza con la columna «Descriptores»")
    anios: list[tuple[int, int, str | None]] = []
    for i, celda in enumerate(filas[0][1:], start=1):
        m = _ANIO.match(celda.strip())
        if not m:
            raise ArchivoInvalido(f"Encabezado de año ilegible: «{celda}»")
        anios.append((i, int(m[1]), m[2]))
    total = mineria = None
    for f in filas[1:]:
        partes = _partes(f[0])
        if partes == _TOTAL:
            if total is not None:
                raise ArchivoInvalido("El total a precios corrientes aparece dos veces")
            total = f
        elif partes[:2] == _TOTAL[:2] and partes[-1] == _MINERIA:
            if mineria is not None:
                raise ArchivoInvalido("La minería a precios corrientes aparece dos veces")
            mineria = f
    if total is None or mineria is None:
        raise ArchivoInvalido("No están el total o la minería a precios corrientes")
    salida: list[DatoAnual] = []
    for i, anio, marca in anios:
        t, mi = _numero(total[i]), _numero(mineria[i])
        if t is not None:
            salida.append(DatoAnual(anio, "vab_total", t, marca))
        if mi is not None:
            salida.append(DatoAnual(anio, "vab_mineria", mi, marca))
        if t is not None and mi is not None and t > 0:
            participacion = (mi / t * 100).quantize(Decimal("0.000001"))
            salida.append(DatoAnual(anio, "participacion_mineria", participacion, marca))
    return salida


def _serie_de_entidad(
    filas: Iterable[Sequence[Any]], nombre: str, cuadro: str, *, sin_sangria: bool
) -> dict[int, Decimal]:
    """El primer valor de cada año en la fila de la entidad (con `sin_sangria`, solo la fila sin sangría)."""
    columnas: dict[int, int] | None = None
    entidad: Sequence[Any] | None = None
    for fila in filas:
        celda = fila[0] if fila else None
        if columnas is None and str(celda or "").strip() == "OOAD":
            columnas = {
                i: int(str(v)) for i, v in enumerate(fila) if v is not None and str(v).strip().isdigit()
            }
            continue
        if columnas is None or not isinstance(celda, str) or celda.strip() != nombre:
            continue
        if sin_sangria and celda != celda.lstrip():
            continue
        if entidad is not None:
            raise ArchivoInvalido(f"La entidad «{nombre}» aparece dos veces en el cuadro {cuadro}")
        entidad = fila
    if columnas is None:
        raise ArchivoInvalido(f"El cuadro {cuadro} no trae el encabezado «OOAD» con los años")
    if entidad is None:
        raise ArchivoInvalido(f"El cuadro {cuadro} no trae la fila de la entidad «{nombre}»")
    serie = {}
    for i, anio in columnas.items():
        valor = _numero(str(entidad[i])) if i < len(entidad) and entidad[i] is not None else None
        if valor is not None:
            serie[anio] = valor
    return serie


def leer_imss(
    filas_i1: Iterable[Sequence[Any]], filas_i2: Iterable[Sequence[Any]], cve_ent: str
) -> list[DatoAnual]:
    nombre = NOMBRE_OOAD.get(cve_ent)
    if nombre is None:
        raise ArchivoInvalido(f"Sin nombre de OOAD del IMSS para la entidad {cve_ent}")
    totales = _serie_de_entidad(filas_i1, nombre, "I.1", sin_sangria=True)
    control = _serie_de_entidad(filas_i2, nombre, "I.2", sin_sangria=False)
    salida = []
    for anio in sorted(totales):
        valor = totales[anio]
        diferencia = valor - control[anio] if anio in control else None
        salida.append(DatoAnual(anio, "puestos_afiliados", valor, None, diferencia or None))
    return salida
