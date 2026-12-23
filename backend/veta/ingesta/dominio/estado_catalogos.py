"""Lectura pura de los extractos de CLUES y de centros de trabajo de «Mi estado» (E13; UI-15, ADR-043).

Los dos catálogos originales (CLUES de la Secretaría de Salud y centros de trabajo de la SEP) traen nombres,
domicilios, teléfonos y RFC de establecimientos, así que **nunca entran a VETA**:
`herramientas/extractos_estado.py` deja un extracto agregado (solo conteos) y este módulo lo lee.
Cada lector recibe las filas del extracto (un `dict` por fila, como `csv.DictReader`) y devuelve
`(variable -> conteo, avisos)`.

- **CLUES** (`cve_ent, cve_institucion, cve_estatus, cve_nivel, establecimientos`): se cuentan solo los
  establecimientos **públicos en operación** (`cve_estatus` = 1 e institución distinta de `SMP`, privados).
  Institución a grupo: IMB, SSA, IMS, IMO, IST y DIF tienen el suyo; cualquier otra pública va a `otras`.
  Nivel de atención: 1, 2 y 3 son `n1`, `n2` y `n3`; cualquier otro (6 «no aplica», sin dato) es `na`.
  Siempre salen las 28 combinaciones `um_<grupo>_<nivel>` y `um_total`: registro completo, cero es un hecho.
- **Centros de trabajo** (`entidad, tipo, control, subcontrol, centros`): se cuentan solo los de
  tipo «escuela» y «plantel (media superior)», por subcontrol. Siempre salen las ocho variables `esc_*`
  y `esc_total`; un subcontrol desconocido va a `esc_otros` con aviso.

Nada se inventa: las cifras de control las calcula el operador del propio extracto.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal

from .estado_fuentes import NOMBRE_ENTIDAD, _llave
from .estatales import ArchivoInvalido

COLUMNAS_CLUES = ("cve_ent", "cve_institucion", "cve_estatus", "cve_nivel", "establecimientos")
COLUMNAS_CENTROS = ("entidad", "tipo", "control", "subcontrol", "centros")

GRUPOS_INSTITUCION = {"IMB": "imb", "SSA": "ssa", "IMS": "ims", "IMO": "imo", "IST": "ist", "DIF": "dif"}
GRUPO_OTRAS = "otras"
GRUPOS_CLUES = (*GRUPOS_INSTITUCION.values(), GRUPO_OTRAS)
NIVELES = {"1": "n1", "2": "n2", "3": "n3"}
NIVEL_NA = "na"
NIVELES_CLUES = (*NIVELES.values(), NIVEL_NA)
# Claves de nivel que se esperan; otra clave se cuenta en `na` pero se avisa.
NIVELES_CONOCIDOS = frozenset({"1", "2", "3", "6", "sin_dato"})
INSTITUCION_PRIVADA = "SMP"
ESTATUS_EN_OPERACION = "1"

VARIABLES_CLUES: list[str] = [f"um_{g}_{n}" for g in GRUPOS_CLUES for n in NIVELES_CLUES] + ["um_total"]

TIPOS_CENTRO = frozenset({"escuela", "plantel (media superior)"})
SUBCONTROL_VARIABLE = {
    "federal": "esc_federal",
    "federal transferido": "esc_federal_transferido",
    "federal transferido-estatal": "esc_federal_transferido_estatal",
    "estatal": "esc_estatal",
    "autonomo": "esc_autonomo",
    "subsidio": "esc_subsidio",
    "privado": "esc_privado",
}
ESC_OTROS = "esc_otros"
VARIABLES_CENTROS: list[str] = [*SUBCONTROL_VARIABLE.values(), ESC_OTROS, "esc_total"]


def _validar_columnas(
    filas: Iterable[Mapping[str, str]], columnas: tuple[str, ...]
) -> list[Mapping[str, str]]:
    lista = list(filas)
    if not lista:
        raise ArchivoInvalido("el extracto no tiene filas")
    faltan = [c for c in columnas if c not in lista[0]]
    if faltan:
        raise ArchivoInvalido(f"al extracto le faltan columnas: {', '.join(faltan)}")
    return lista


def _conteo(texto: object, donde: str) -> Decimal:
    t = str(texto if texto is not None else "").strip()
    if not t.isdigit():
        raise ArchivoInvalido(f"{donde}: el conteo no es un entero mayor o igual a 0: «{t}»")
    return Decimal(int(t))


def leer_extracto_clues(
    filas: Iterable[Mapping[str, str]], cve_ent: str
) -> tuple[dict[str, Decimal], list[str]]:
    """Unidades médicas públicas en operación de la entidad, por grupo de institución y nivel de atención."""
    lista = _validar_columnas(filas, COLUMNAS_CLUES)
    de_la_entidad = [f for f in lista if str(f["cve_ent"]).strip().zfill(2) == cve_ent]
    if not de_la_entidad:
        raise ArchivoInvalido(f"el extracto de CLUES no tiene filas de la entidad {cve_ent}")
    cuenta = {v: Decimal(0) for v in VARIABLES_CLUES}
    avisos: list[str] = []
    for fila in de_la_entidad:
        n = _conteo(fila["establecimientos"], "CLUES")
        estatus = str(fila["cve_estatus"]).strip()
        institucion = str(fila["cve_institucion"]).strip()
        if estatus != ESTATUS_EN_OPERACION or institucion == INSTITUCION_PRIVADA:
            continue
        grupo = GRUPOS_INSTITUCION.get(institucion, GRUPO_OTRAS)
        clave_nivel = str(fila["cve_nivel"]).strip()
        if clave_nivel not in NIVELES_CONOCIDOS:
            aviso = f"CLUES: clave de nivel de atención inesperada «{clave_nivel}» (se cuenta como «na»)"
            if aviso not in avisos:
                avisos.append(aviso)
        nivel = NIVELES.get(clave_nivel, NIVEL_NA)
        cuenta[f"um_{grupo}_{nivel}"] += n
    cuenta["um_total"] = sum((cuenta[v] for v in VARIABLES_CLUES if v != "um_total"), Decimal(0))
    return cuenta, avisos


def leer_extracto_centros(
    filas: Iterable[Mapping[str, str]], cve_ent: str
) -> tuple[dict[str, Decimal], list[str]]:
    """Escuelas (todos los niveles) y planteles de media superior de la entidad, por subcontrol."""
    lista = _validar_columnas(filas, COLUMNAS_CENTROS)
    nombre = NOMBRE_ENTIDAD.get(cve_ent)
    if nombre is None:
        raise ArchivoInvalido(f"entidad {cve_ent} sin nombre registrado para leer los centros de trabajo")
    de_la_entidad = [f for f in lista if _llave(str(f["entidad"])) == _llave(nombre)]
    if not de_la_entidad:
        raise ArchivoInvalido(f"el extracto de centros de trabajo no tiene filas de {nombre}")
    cuenta = {v: Decimal(0) for v in VARIABLES_CENTROS}
    avisos: list[str] = []
    for fila in de_la_entidad:
        n = _conteo(fila["centros"], "centros de trabajo")
        if _llave(str(fila["tipo"])) not in TIPOS_CENTRO:
            continue
        subcontrol = _llave(str(fila["subcontrol"]))
        variable = SUBCONTROL_VARIABLE.get(subcontrol)
        if variable is None:
            variable = ESC_OTROS
            aviso = (
                f"centros de trabajo: subcontrol desconocido «{str(fila['subcontrol']).strip()}» (va a otros)"
            )
            if aviso not in avisos:
                avisos.append(aviso)
        cuenta[variable] += n
    cuenta["esc_total"] = sum((cuenta[v] for v in VARIABLES_CENTROS if v != "esc_total"), Decimal(0))
    return cuenta, avisos
