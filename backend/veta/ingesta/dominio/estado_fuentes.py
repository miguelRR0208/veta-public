"""Lectura pura de las fuentes estatales de «Mi estado» (E13, sesión 4; UI-15, ADR-043).

Cuatro archivos públicos que solo se usan a nivel de entidad. Cada lector recibe texto o filas ya abiertas y
devuelve una cifra por año y variable (`DatoAnual`), sin tocar disco ni base:

- **EFIPEM estatal del INEGI** (F-01): ingresos y egresos del gobierno del estado, un archivo por año. De cada
  año se toman el total (`CATEGORIA` = «Tema») y los capítulos. Los ingresos se suman en cinco grupos
  (decisión del 15 nov 2026): impuestos; derechos, productos y aprovechamientos (con contribuciones de
  mejoras); participaciones federales; aportaciones federales; y financiamiento. Un capítulo que no cabe en
  ninguno va a «otros» y se avisa: nada se pierde ni se reparte. Los egresos se dan en porcentaje del total,
  capítulo por capítulo, como se publican. Los montos se guardan en **millones de pesos corrientes** (el
  archivo trae pesos; dividir entre un millón conserva hasta el último peso con seis decimales).
- **ENVE del INEGI, tabla 1.4** (F-01): prevalencia delictiva por cada diez mil unidades económicas, por
  entidad y sus ocho delitos más frecuentes. La encuesta mide el año anterior a su levantamiento. Los ocho
  delitos cambian de un levantamiento a otro: el que no está en un año no produce fila (no es cero).
- **Pobreza multidimensional del INEGI, indicadores por entidad** (F-01): la hoja de la entidad trae la serie
  ya en porcentaje; se toma lo publicado (pobreza, moderada, extrema y carencia por acceso a los servicios de
  salud), sin recalcular nada con otra población.
- **Incidencia delictiva estatal del SESNSP** (F-16): carpetas de investigación por mes. Se suman los doce
  meses de cada año para cinco delitos (decisión del 15 nov 2026): homicidio doloso, extorsión, robo,
  violencia familiar y daño a la propiedad. Un año con menos de doce meses no se suma: un acumulado a la
  fecha no se compara con años completos (R11).

Nada se inventa: un dato vacío no produce fila. Las cifras esperadas de las pruebas se calculan del archivo.
"""

import csv
import io
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from .estatales import ArchivoInvalido, DatoAnual

# Nombre de la entidad como lo escriben estas fuentes, comprobado contra los archivos de Zacatecas. Se agrega
# una entidad cuando se cargue (y se compruebe) su archivo.
NOMBRE_ENTIDAD = {"32": "Zacatecas"}
# Nombre de la hoja de la entidad en `pm_ef_2024.xlsx` (indicadores de pobreza por entidad federativa).
HOJA_POBREZA = {"32": "Zac."}

SEIS = Decimal("0.000001")
MILLON = Decimal(1_000_000)
EFIPEM_DESDE = 2015  # desde 2015 los capítulos de ingresos son estables (decisión del 15 nov 2026)


def _llave(texto: str) -> str:
    """Sin acentos, en minúsculas y con los espacios colapsados: para comparar nombres de categorías."""
    sin_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return " ".join(sin_acentos.lower().split())


def _decimal(texto: object, donde: str) -> Decimal | None:
    t = str(texto if texto is not None else "").strip().replace(",", "")
    if not t or t.upper() in ("NA", "ND", "N/D", "-"):
        return None
    try:
        return Decimal(t)
    except InvalidOperation as error:
        raise ArchivoInvalido(f"{donde}: valor que no es número: «{t}»") from error


# ------------------------------------------------------------------------------------------- EFIPEM

GRUPOS_INGRESO = {
    "impuestos": "ing_impuestos",
    "derechos": "ing_derechos_productos",
    "productos": "ing_derechos_productos",
    "aprovechamientos": "ing_derechos_productos",
    "contribuciones de mejoras": "ing_derechos_productos",
    "participaciones federales": "ing_participaciones",
    "aportaciones federales": "ing_aportaciones",
    "financiamiento": "ing_financiamiento",
}
ING_OTROS = "ing_otros"
CAPITULOS_EGRESO = {
    "servicios personales": "egr_pct_servicios_personales",
    "materiales y suministros": "egr_pct_materiales",
    "servicios generales": "egr_pct_servicios_generales",
    "transferencias, asignaciones, subsidios y otras ayudas": "egr_pct_transferencias",
    "bienes muebles, inmuebles e intangibles": "egr_pct_bienes",
    "inversion publica": "egr_pct_inversion_publica",
    "inversiones financieras y otras provisiones": "egr_pct_inversiones_financieras",
    "recursos asignados a municipios": "egr_pct_municipios",
    "deuda publica": "egr_pct_deuda",
    "disponibilidad final": "egr_pct_disponibilidad_final",
}
EGR_OTROS = "egr_pct_otros"
_COLUMNAS_EFIPEM = ("ANIO", "CVE_ENT", "TEMA", "CATEGORIA", "DESCRIPCION_CATEGORIA", "VALOR", "ESTATUS")


def _capitulos(
    filas: Sequence[Mapping[str, str]], tema: str, anio: int
) -> tuple[Decimal, list[tuple[str, Decimal]]]:
    """El total del tema («Ingresos» o «Egresos») y sus capítulos, en pesos."""
    total: Decimal | None = None
    capitulos: list[tuple[str, Decimal]] = []
    for f in filas:
        if _llave(f["TEMA"]) != tema:
            continue
        categoria = _llave(f["CATEGORIA"])
        if categoria not in ("tema", "capitulo"):
            continue
        valor = _decimal(f["VALOR"], f"EFIPEM {anio}, {f['DESCRIPCION_CATEGORIA']}")
        if valor is None:
            continue
        if categoria == "tema":
            if total is not None:
                raise ArchivoInvalido(f"EFIPEM {anio}: el total de {tema} aparece dos veces")
            total = valor
        else:
            capitulos.append((_llave(f["DESCRIPCION_CATEGORIA"]), valor))
    if total is None or total <= 0:
        raise ArchivoInvalido(f"EFIPEM {anio}: no está el total de {tema} de la entidad")
    return total, capitulos


def leer_efipem(texto: str, cve_ent: str) -> tuple[list[DatoAnual], list[str]]:
    """Las cifras de un año de la entidad y los avisos (capítulos que no caben en los grupos).

    La marca es «P» si el INEGI publica el año como cifras preliminares. `diferencia_control` del total de
    ingresos es total − suma de capítulos, si no es cero.
    """
    lector = csv.DictReader(io.StringIO(texto))
    faltan = [c for c in _COLUMNAS_EFIPEM if c not in (lector.fieldnames or ())]
    if faltan:
        raise ArchivoInvalido(f"El archivo de la EFIPEM no trae las columnas {', '.join(faltan)}")
    filas = [f for f in lector if (f["CVE_ENT"] or "").strip().zfill(2) == cve_ent]
    if not filas:
        raise ArchivoInvalido(f"El archivo de la EFIPEM no trae filas de la entidad {cve_ent}")
    anios = {(f["ANIO"] or "").strip() for f in filas}
    if len(anios) != 1 or not next(iter(anios)).isdigit():
        raise ArchivoInvalido(f"El archivo de la EFIPEM trae más de un año o ninguno: {sorted(anios)}")
    anio = int(next(iter(anios)))
    marca = "P" if any("preliminar" in _llave(f["ESTATUS"]) for f in filas) else None
    avisos: list[str] = []
    salida: list[DatoAnual] = []

    total_ing, capitulos_ing = _capitulos(filas, "ingresos", anio)
    grupos: dict[str, Decimal] = defaultdict(Decimal)
    for nombre, valor in capitulos_ing:
        variable = GRUPOS_INGRESO.get(nombre, ING_OTROS)
        if variable == ING_OTROS:
            avisos.append(
                f"{anio}: el capítulo de ingresos «{nombre}» no cabe en los cinco grupos; va a «otros»"
            )
        grupos[variable] += valor
    diferencia = total_ing - sum(grupos.values(), Decimal(0))
    salida.append(DatoAnual(anio, "ing_total", total_ing / MILLON, marca, (diferencia / MILLON) or None))
    salida += [DatoAnual(anio, variable, valor / MILLON, marca) for variable, valor in sorted(grupos.items())]
    federal = grupos.get("ing_participaciones", Decimal(0)) + grupos.get("ing_aportaciones", Decimal(0))
    salida.append(DatoAnual(anio, "ing_pct_federal", (federal / total_ing * 100).quantize(SEIS), marca))

    total_egr, capitulos_egr = _capitulos(filas, "egresos", anio)
    porcentajes: dict[str, Decimal] = defaultdict(Decimal)
    for nombre, valor in capitulos_egr:
        variable = CAPITULOS_EGRESO.get(nombre, EGR_OTROS)
        if variable == EGR_OTROS:
            avisos.append(f"{anio}: el capítulo de egresos «{nombre}» no está en el catálogo; va a «otros»")
        porcentajes[variable] += valor
    salida.append(DatoAnual(anio, "egr_total", total_egr / MILLON, marca))
    salida += [
        DatoAnual(anio, variable, (valor / total_egr * 100).quantize(SEIS), marca)
        for variable, valor in sorted(porcentajes.items())
    ]
    return salida, avisos


# --------------------------------------------------------------------------------------------- ENVE

DELITOS_ENVE = {
    "extorsion": "enve_extorsion",
    "robo hormiga": "enve_robo_hormiga",
    "robo/asalto de bienes o dinero": "enve_robo_asalto",
    "fraude": "enve_fraude",
    "robo de mercancia en transito": "enve_robo_mercancia",
    "actos de corrupcion": "enve_corrupcion",
    "danos a instalaciones, maquinaria o equipo": "enve_danos",
    "robo total o parcial de vehiculo": "enve_robo_vehiculo",
    "delito informatico": "enve_delito_informatico",
}
ENVE_TOTAL = "enve_prevalencia"
DELITOS_POR_ENTIDAD = 8
_NOTA_AL_PIE = re.compile(r"\d+$")
_ANIO_ENVE = re.compile(r"enve_?(\d{4})", re.IGNORECASE)


def anio_de_enve(nombre: str) -> int:
    """El año del levantamiento, del nombre del archivo o de su carpeta (`enve2024_…`, `enve_2026_…`)."""
    m = _ANIO_ENVE.search(nombre)
    if not m:
        raise ArchivoInvalido(f"«{nombre}» no dice de qué levantamiento de la ENVE es")
    return int(m[1])


def leer_enve(texto: str, anio_levantamiento: int, cve_ent: str) -> tuple[list[DatoAnual], list[str]]:
    """La prevalencia de la entidad y la de sus ocho delitos, con el año de referencia (el anterior al
    levantamiento). Un delito que no está en el catálogo se avisa y no entra: no hay variable donde
    ponerlo."""
    entidad = NOMBRE_ENTIDAD.get(cve_ent)
    if entidad is None:
        raise ArchivoInvalido(f"Sin nombre de la entidad {cve_ent} para la ENVE: agrégalo y compruébalo")
    filas = [f for f in csv.reader(io.StringIO(texto)) if f and f[0].strip()]
    if not filas or len(filas[0]) < 2 or "prevalencia" not in _llave(" ".join(filas[0])):
        raise ArchivoInvalido("La tabla no es la 1.4 de la ENVE (tasa de prevalencia por entidad y delito)")
    inicio = next((i for i, f in enumerate(filas) if f[0].strip() == entidad), None)
    if inicio is None:
        raise ArchivoInvalido(f"La tabla 1.4 de la ENVE no trae a «{entidad}»")
    referencia = anio_levantamiento - 1
    total = _decimal(filas[inicio][1], f"ENVE {anio_levantamiento}, {entidad}")
    salida = [DatoAnual(referencia, ENVE_TOTAL, total.quantize(SEIS))] if total is not None else []
    avisos: list[str] = []
    # La tabla da, bajo cada entidad, exactamente sus ocho delitos más frecuentes: no se lee más allá.
    for f in filas[inicio + 1 : inicio + 1 + DELITOS_POR_ENTIDAD]:
        if len(f) < 2 or not f[1].strip():
            break  # notas al pie: la entidad trae menos renglones
        nombre = _llave(_NOTA_AL_PIE.sub("", f[0].strip()))
        variable = DELITOS_ENVE.get(nombre)
        if variable is None:
            avisos.append(f"ENVE {anio_levantamiento}: el delito «{f[0].strip()}» no está en el catálogo")
            continue
        valor = _decimal(f[1], f"ENVE {anio_levantamiento}, {f[0].strip()}")
        if valor is not None:
            salida.append(DatoAnual(referencia, variable, valor.quantize(SEIS)))
    return salida, avisos


# ------------------------------------------------------------------------------------------ pobreza

INDICADORES_POBREZA = {
    "poblacion en situacion de pobreza": "pob_pobreza",
    "poblacion en situacion de pobreza moderada": "pob_moderada",
    "poblacion en situacion de pobreza extrema": "pob_extrema",
    "carencia por acceso a los servicios de salud": "car_salud",
}


def leer_pobreza(filas: Iterable[Sequence[Any]], cve_ent: str) -> list[DatoAnual]:
    """Los porcentajes publicados de la hoja de la entidad, por año. El bloque «Porcentaje» se ubica por su
    encabezado; el renglón siguiente trae los años."""
    if cve_ent not in HOJA_POBREZA:
        raise ArchivoInvalido(f"Sin hoja de pobreza para la entidad {cve_ent}: agrégala y compruébala")
    columnas: dict[int, int] | None = None
    desde: int | None = None
    salida: list[DatoAnual] = []
    vistos: set[str] = set()
    for fila in filas:
        celdas = list(fila)
        if desde is None:
            desde = next(
                (i for i, c in enumerate(celdas) if isinstance(c, str) and _llave(c) == "porcentaje"), None
            )
            continue
        if columnas is None:
            # Solo el bloque de años que empieza bajo «Porcentaje»: después viene otro (carencias promedio)
            # con los mismos años, separado por una celda vacía.
            columnas = {}
            for i, c in enumerate(celdas):
                if i < desde:
                    continue
                texto = str(c).strip() if c is not None else ""
                if texto.isdigit() and len(texto) == 4:
                    columnas[i] = int(texto)
                elif columnas:
                    break
            if not columnas:
                raise ArchivoInvalido("La hoja de pobreza no trae los años bajo «Porcentaje»")
            continue
        etiqueta = next((_llave(c) for c in celdas[:desde] if isinstance(c, str) and c.strip()), None)
        variable = INDICADORES_POBREZA.get(etiqueta or "")
        if variable is None:
            continue
        if variable in vistos:
            raise ArchivoInvalido(f"El indicador «{etiqueta}» aparece dos veces en la hoja de pobreza")
        vistos.add(variable)
        for i, anio in columnas.items():
            valor = _decimal(celdas[i] if i < len(celdas) else None, f"pobreza {anio}, {etiqueta}")
            if valor is not None:
                salida.append(DatoAnual(anio, variable, valor.quantize(SEIS)))
    if desde is None or columnas is None:
        raise ArchivoInvalido("La hoja de pobreza no trae el bloque «Porcentaje»")
    faltan = sorted(set(INDICADORES_POBREZA.values()) - vistos)
    if faltan:
        raise ArchivoInvalido(f"La hoja de pobreza no trae los indicadores {', '.join(faltan)}")
    return sorted(salida, key=lambda d: (d.anio, d.variable))


# --------------------------------------------------------------------------------------- incidencia

# (columna del archivo, valor) → variable. El homicidio doloso es un subtipo; los demás, tipos de delito.
DELITOS_SESNSP: dict[tuple[str, str], str] = {
    ("subtipo_delito", "homicidio doloso"): "carpetas_homicidio_doloso",
    ("tipo_delito", "extorsion"): "carpetas_extorsion",
    ("tipo_delito", "robo"): "carpetas_robo",
    ("tipo_delito", "violencia familiar"): "carpetas_violencia_familiar",
    ("tipo_delito", "dano a la propiedad"): "carpetas_dano_propiedad",
}
COLUMNAS_SESNSP = ("anio", "clave_ent", "tipo_delito", "subtipo_delito", "mes", "incidencia_delictiva")
MESES_DEL_ANIO = 12


def leer_incidencia(filas: Iterable[Mapping[str, str]], cve_ent: str) -> tuple[list[DatoAnual], list[str]]:
    """Carpetas por año y delito de la entidad, sumando los meses. Solo años con los doce meses; los
    incompletos se avisan y no entran."""
    sumas: dict[tuple[int, str], Decimal] = defaultdict(Decimal)
    meses: dict[int, set[str]] = defaultdict(set)
    for n, f in enumerate(filas, start=2):
        if (f.get("clave_ent") or "").strip().zfill(2) != cve_ent:
            continue
        texto_anio = (f.get("anio") or "").strip()
        if not texto_anio.isdigit():
            raise ArchivoInvalido(f"Incidencia, fila {n}: año ilegible «{texto_anio}»")
        anio = int(texto_anio)
        meses[anio].add(_llave(f.get("mes") or ""))
        valor = _decimal(f.get("incidencia_delictiva"), f"incidencia, fila {n}")
        for (columna, nombre), variable in DELITOS_SESNSP.items():
            if _llave(f.get(columna) or "") == nombre:
                sumas[(anio, variable)] += valor or Decimal(0)
    if not meses:
        raise ArchivoInvalido(f"El archivo de incidencia no trae filas de la entidad {cve_ent}")
    completos = {a for a, m in meses.items() if len(m) == MESES_DEL_ANIO}
    avisos = [
        f"{a}: solo trae {len(m)} meses; no se suma (un acumulado no se compara con años completos)"
        for a, m in sorted(meses.items())
        if a not in completos
    ]
    variables = sorted(set(DELITOS_SESNSP.values()))
    salida = [
        DatoAnual(anio, variable, sumas[(anio, variable)])
        for anio in sorted(completos)
        for variable in variables
        if (anio, variable) in sumas
    ]
    sin_filas = sorted(v for v in variables if not any(d.variable == v for d in salida))
    if completos and sin_filas:
        raise ArchivoInvalido(f"El archivo de incidencia no trae los delitos {', '.join(sin_filas)}")
    return salida, avisos
