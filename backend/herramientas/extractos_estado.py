"""Extractos agregados de dos archivos públicos que no pueden entrar a VETA tal como vienen (E13).

El catálogo CLUES de la Secretaría de Salud y el catálogo de centros de trabajo de la SEP traen nombres,
domicilios, teléfonos y RFC de establecimientos. Este script deja un **extracto agregado**: solo conteos por
combinación de claves, sin ninguna fila por establecimiento. El extracto es lo que se sube a VETA; el original
nunca entra.

Uso (desde `backend/`, solo biblioteca estándar y `openpyxl`; no importa nada de Django ni de `veta`):

    python -m herramientas.extractos_estado clues <original.xlsx> <salida.csv>
    python -m herramientas.extractos_estado centros <original.csv> <salida.csv>

Al terminar imprime la ruta y el SHA-256 del original, las filas leídas, las filas del extracto y el total,
para copiarlos a la ficha de la versión.

Columnas de salida (sin palabras que el filtro de VETA tome por dato personal):
- CLUES: `cve_ent,cve_institucion,cve_estatus,cve_nivel,establecimientos`.
- Centros: `entidad,tipo,control,subcontrol,centros`.
"""

import argparse
import csv
import hashlib
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

COLUMNAS_CLUES = ["cve_ent", "cve_institucion", "cve_estatus", "cve_nivel", "establecimientos"]
COLUMNAS_CENTROS = ["entidad", "tipo", "control", "subcontrol", "centros"]

# Columnas del original de CLUES que se usan (y su nombre en el extracto).
ORIGEN_CLUES = {
    "cve_ent": "CLAVE DE LA ENTIDAD",
    "cve_institucion": "CLAVE DE LA INSTITUCION",
    "cve_estatus": "CLAVE ESTATUS DE OPERACION",
    "cve_nivel": "CLAVE NIVEL ATENCION",
}
# Columnas del original de centros de trabajo que se usan.
ORIGEN_CENTROS = {
    "entidad": "inmueble_c_nom_ent",
    "tipo": "c_tipo",
    "control": "sostenimiento_c_control",
    "subcontrol": "sostenimiento_c_subcontrol",
}

Combinacion = tuple[str, str, str, str, int]


class ExtractoInvalido(ValueError):
    """El original no tiene la forma esperada."""


def _clave(valor: object) -> str:
    """Clave como texto limpio: sin espacios, sin «.0» de las celdas numéricas; vacío es `sin_dato`."""
    if valor is None:
        return "sin_dato"
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    texto = str(valor).strip()
    return texto or "sin_dato"


def _texto(valor: object) -> str:
    texto = str(valor if valor is not None else "").strip()
    return texto or "sin dato"


def agregar_clues(filas: Iterable[Mapping[str, object]]) -> list[Combinacion]:
    """Cuenta establecimientos por (entidad, institución, estatus, nivel), ordenado por las cuatro claves.

    Cada fila trae las columnas del original (`ORIGEN_CLUES`). La entidad se rellena a dos dígitos.
    """
    cuenta: Counter[tuple[str, str, str, str]] = Counter()
    for fila in filas:
        ent = _clave(fila.get(ORIGEN_CLUES["cve_ent"]))
        if ent.isdigit():
            ent = ent.zfill(2)
        llave = (
            ent,
            _clave(fila.get(ORIGEN_CLUES["cve_institucion"])),
            _clave(fila.get(ORIGEN_CLUES["cve_estatus"])),
            _clave(fila.get(ORIGEN_CLUES["cve_nivel"])),
        )
        cuenta[llave] += 1
    return [(*llave, n) for llave, n in sorted(cuenta.items())]


def agregar_centros(filas: Iterable[Mapping[str, str]]) -> list[Combinacion]:
    """Cuenta centros por (entidad, tipo, control, subcontrol), ordenado. Los textos se conservan."""
    cuenta: Counter[tuple[str, str, str, str]] = Counter()
    for fila in filas:
        llave = (
            _texto(fila.get(ORIGEN_CENTROS["entidad"])),
            _texto(fila.get(ORIGEN_CENTROS["tipo"])),
            _texto(fila.get(ORIGEN_CENTROS["control"])),
            _texto(fila.get(ORIGEN_CENTROS["subcontrol"])),
        )
        cuenta[llave] += 1
    return [(*llave, n) for llave, n in sorted(cuenta.items())]


# ------------------------------------------------------------------------------------------- lectura


def filas_clues(ruta: Path) -> Iterable[dict[str, object]]:
    """Recorre en flujo la primera hoja `CLUES_*` del XLSX; el encabezado está en la fila 1."""
    from openpyxl import load_workbook

    libro = load_workbook(ruta, read_only=True, data_only=True)
    try:
        hojas = [h for h in libro.sheetnames if h.upper().startswith("CLUES_")]
        if not hojas:
            raise ExtractoInvalido(f"sin hoja que empiece con «CLUES_»; hojas: {libro.sheetnames}")
        hoja = libro[hojas[0]]
        filas = hoja.iter_rows(values_only=True)
        encabezado = [str(c).strip() if c is not None else "" for c in next(filas, ())]
        faltan = [c for c in ORIGEN_CLUES.values() if c not in encabezado]
        if faltan:
            raise ExtractoInvalido(f"faltan columnas en la hoja {hojas[0]}: {faltan}")
        posicion = {c: encabezado.index(c) for c in ORIGEN_CLUES.values()}
        for fila in filas:
            if fila is None or all(c is None for c in fila):
                continue
            yield {col: (fila[i] if i < len(fila) else None) for col, i in posicion.items()}
    finally:
        libro.close()


def filas_centros(ruta: Path) -> Iterable[dict[str, str]]:
    """Recorre en flujo el CSV de centros de trabajo, con solo las cuatro columnas que se usan."""
    with ruta.open(encoding="utf-8-sig", errors="replace", newline="") as f:
        lector = csv.DictReader(f)
        faltan = [c for c in ORIGEN_CENTROS.values() if c not in (lector.fieldnames or [])]
        if faltan:
            raise ExtractoInvalido(f"faltan columnas en el CSV: {faltan}")
        for fila in lector:
            yield {c: fila.get(c) or "" for c in ORIGEN_CENTROS.values()}


def escribir(ruta: Path, columnas: list[str], filas: list[Combinacion]) -> None:
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(columnas)
        w.writerows(filas)


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def _contar(filas: Iterable[Any], leidas: list[int]) -> Iterable[Any]:
    for fila in filas:
        leidas[0] += 1
        yield fila


def generar(tipo: str, original: Path, salida: Path) -> tuple[int, list[Combinacion]]:
    """Genera el extracto; devuelve (filas leídas, filas del extracto)."""
    leidas = [0]
    if tipo == "clues":
        extracto = agregar_clues(_contar(filas_clues(original), leidas))
        escribir(salida, COLUMNAS_CLUES, extracto)
    else:
        extracto = agregar_centros(_contar(filas_centros(original), leidas))
        escribir(salida, COLUMNAS_CENTROS, extracto)
    return leidas[0], extracto


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Extracto agregado de CLUES o del catálogo de centros de trabajo."
    )
    p.add_argument("tipo", choices=["clues", "centros"])
    p.add_argument("original", type=Path)
    p.add_argument("salida", type=Path)
    args = p.parse_args(argv)
    try:
        leidas, extracto = generar(args.tipo, args.original, args.salida)
    except (ExtractoInvalido, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Original: {args.original}")
    print(f"SHA-256 del original: {sha256(args.original)}")
    print(f"Filas leídas: {leidas}")
    print(f"Filas del extracto: {len(extracto)}")
    print(f"Total (suma de conteos): {sum(f[4] for f in extracto)}")
    print(f"Extracto: {args.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
