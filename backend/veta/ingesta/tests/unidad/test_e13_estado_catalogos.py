"""E13: extractos agregados de CLUES y de centros de trabajo, y su lectura en VETA.
Datos sintéticos e inventados; con `VETA_DATOS_PUBLICOS`, también los archivos reales (los esperados se
calculan del propio extracto, no se escriben a mano, salvo las cifras publicadas de Zacatecas).
"""

import csv
import os
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook

from herramientas.extractos_estado import (
    COLUMNAS_CENTROS,
    COLUMNAS_CLUES,
    agregar_centros,
    agregar_clues,
    generar,
    main,
    sha256,
)
from veta.ingesta.dominio.estado_catalogos import (
    VARIABLES_CENTROS,
    VARIABLES_CLUES,
    leer_extracto_centros,
    leer_extracto_clues,
)
from veta.ingesta.dominio.estatales import ArchivoInvalido
from veta.ingesta.dominio.filtro import Sensibilidad, clasificar_columna

# ------------------------------------------------------------------------------------------- CLUES

ENC_CLUES = [
    "CLAVE DE LA ENTIDAD",
    "CLAVE DE LA INSTITUCION",
    "CLAVE ESTATUS DE OPERACION",
    "CLAVE NIVEL ATENCION",
    "NOMBRE DE LA UNIDAD",
    "DOMICILIO",
    "RFC",
]


def _fila(ent: object, inst: object, est: object, niv: object) -> dict[str, object]:
    return {
        "CLAVE DE LA ENTIDAD": ent,
        "CLAVE DE LA INSTITUCION": inst,
        "CLAVE ESTATUS DE OPERACION": est,
        "CLAVE NIVEL ATENCION": niv,
    }


def test_agregar_clues_cuenta_ordena_y_limpia_las_claves() -> None:
    filas = [
        _fila(32, "SSA", 1, 1),
        _fila("32", " SSA ", "1", "1"),
        _fila(1.0, "IMS", 1, 2),
        _fila("32", None, "", 6),
        _fila("32", "SMP", 1, None),
    ]
    assert agregar_clues(filas) == [
        ("01", "IMS", "1", "2", 1),
        ("32", "SMP", "1", "sin_dato", 1),
        ("32", "SSA", "1", "1", 2),
        ("32", "sin_dato", "sin_dato", "6", 1),
    ]


def test_agregar_centros_cuenta_ordena_y_conserva_los_textos() -> None:
    def f(ent: str, tipo: str, ctl: str, sub: str) -> dict[str, str]:
        return {
            "inmueble_c_nom_ent": ent,
            "c_tipo": tipo,
            "sostenimiento_c_control": ctl,
            "sostenimiento_c_subcontrol": sub,
        }

    filas = [
        f("ZACATECAS", "escuela", "público", "Estatal"),
        f(" ZACATECAS ", "escuela", "público", "Estatal"),
        f("ZACATECAS", "biblioteca", "", ""),
        f("DURANGO", "escuela", "privado", "Privado"),
    ]
    assert agregar_centros(filas) == [
        ("DURANGO", "escuela", "privado", "Privado", 1),
        ("ZACATECAS", "biblioteca", "sin dato", "sin dato", 1),
        ("ZACATECAS", "escuela", "público", "Estatal", 2),
    ]


def _escribir_xlsx(ruta: Path) -> None:
    libro = Workbook()
    hoja = libro.active
    assert hoja is not None
    hoja.title = "CLUES_202610"
    hoja.append(ENC_CLUES)
    hoja.append(["32", "SSA", "1", "1", "Clínica Inventada Uno", "Calle Falsa 123", "AAA010101AAA"])
    hoja.append(["32", "SSA", "1", "1", "Clínica Inventada Dos", "Calle Falsa 456", "BBB020202BBB"])
    hoja.append(["32", "SMP", "1", "6", "Sanatorio Imaginario", "Avenida Ficticia 9", "CCC030303CCC"])
    hoja.append(["14", "IMS", "2", "3", "Hospital Inventado", "Plaza Falsa 1", "DDD040404DDD"])
    otra = libro.create_sheet("HORARIOS_202610")
    otra.append(["CLUES", "HORARIO"])
    otra.append(["XXXX", "24 horas"])
    libro.save(ruta)


def test_ida_y_vuelta_de_clues_no_deja_columnas_ni_textos_personales(tmp_path: Path) -> None:
    origen = tmp_path / "clues.xlsx"
    salida = tmp_path / "extracto_clues.csv"
    _escribir_xlsx(origen)
    leidas, extracto = generar("clues", origen, salida)
    assert leidas == 4
    assert len(extracto) == 3
    contenido = salida.read_text(encoding="utf-8")
    assert "\r" not in contenido
    assert not contenido.startswith("﻿")
    filas = list(csv.DictReader(contenido.splitlines()))
    assert list(filas[0]) == list(COLUMNAS_CLUES)
    assert sum(int(f["establecimientos"]) for f in filas) == 4
    for prohibido in ("Clínica", "Inventad", "Calle", "Avenida", "AAA0101", "Sanatorio", "RFC", "DOMICILIO"):
        assert prohibido not in contenido
    datos, avisos = leer_extracto_clues(filas, "32")
    assert datos["um_ssa_n1"] == Decimal(2)
    assert datos["um_total"] == Decimal(2)
    assert avisos == []


def test_ida_y_vuelta_de_centros(tmp_path: Path) -> None:
    origen = tmp_path / "cnct.csv"
    salida = tmp_path / "extracto_centros.csv"
    columnas = [
        "clave_ct",
        "nombre_ct",
        "inmueble_c_nom_ent",
        "c_tipo",
        "sostenimiento_c_control",
        "sostenimiento_c_subcontrol",
        "domicilio",
    ]
    filas = [
        ["32A001", "Escuela Inventada", "ZACATECAS", "escuela", "público", "Estatal", "Calle Falsa 1"],
        ["32A002", "Escuela Imaginaria", "ZACATECAS", "escuela", "privado", "Privado", "Calle Falsa 2"],
        ["32A003", "Biblioteca Ficticia", "ZACATECAS", "biblioteca", "público", "Federal", "Calle Falsa 3"],
    ]
    with origen.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(columnas)
        w.writerows(filas)
    leidas, extracto = generar("centros", origen, salida)
    assert leidas == 3
    assert len(extracto) == 3
    contenido = salida.read_text(encoding="utf-8")
    assert contenido.splitlines()[0] == ",".join(COLUMNAS_CENTROS)
    for prohibido in ("Inventada", "Imaginaria", "Ficticia", "Calle", "32A00", "domicilio"):
        assert prohibido not in contenido
    datos, _ = leer_extracto_centros(csv.DictReader(contenido.splitlines()), "32")
    assert datos["esc_estatal"] == Decimal(1)
    assert datos["esc_privado"] == Decimal(1)
    assert datos["esc_total"] == Decimal(2)


def test_clues_sin_una_columna_da_error_claro(tmp_path: Path) -> None:
    libro = Workbook()
    hoja = libro.active
    assert hoja is not None
    hoja.title = "CLUES_202610"
    hoja.append(["CLAVE DE LA ENTIDAD", "CLAVE DE LA INSTITUCION"])
    libro.save(tmp_path / "malo.xlsx")
    assert main(["clues", str(tmp_path / "malo.xlsx"), str(tmp_path / "s.csv")]) == 1


def test_ninguna_columna_de_los_extractos_es_dato_personal() -> None:
    for columna in [*COLUMNAS_CLUES, *COLUMNAS_CENTROS]:
        assert clasificar_columna(columna) is Sensibilidad.NINGUNA, columna


# --------------------------------------------------------------------------------- lectores (VETA)


def _clues(*filas: tuple[str, str, str, str, str]) -> list[dict[str, str]]:
    return [dict(zip(COLUMNAS_CLUES, f, strict=True)) for f in filas]


def test_leer_clues_cuenta_solo_publicos_en_operacion_y_siempre_las_28() -> None:
    filas = _clues(
        ("32", "IMB", "1", "1", "10"),
        ("32", "SSA", "1", "2", "3"),
        ("32", "SMP", "1", "1", "99"),  # privado: fuera
        ("32", "SSA", "3", "1", "50"),  # fuera de operación: fuera
        ("32", "SSA", "2", "1", "50"),  # pendiente: fuera
        ("32", "SDN", "1", "3", "2"),  # otra pública
        ("32", "FGJ", "1", "6", "4"),  # nivel na
        ("32", "IMS", "1", "sin_dato", "1"),
        ("14", "IMB", "1", "1", "77"),  # otra entidad
    )
    datos, avisos = leer_extracto_clues(filas, "32")
    assert len(VARIABLES_CLUES) == 29
    assert set(datos) == set(VARIABLES_CLUES)
    assert datos["um_imb_n1"] == Decimal(10)
    assert datos["um_ssa_n2"] == Decimal(3)
    assert datos["um_otras_n3"] == Decimal(2)
    assert datos["um_otras_na"] == Decimal(4)
    assert datos["um_ims_na"] == Decimal(1)
    assert datos["um_dif_n1"] == Decimal(0)
    assert datos["um_total"] == Decimal(20)
    assert datos["um_total"] == sum(v for k, v in datos.items() if k != "um_total")
    assert avisos == []


def test_leer_clues_avisa_nivel_inesperado_y_falla_con_conteo_malo_o_sin_entidad() -> None:
    datos, avisos = leer_extracto_clues(_clues(("32", "SSA", "1", "9", "2")), "32")
    assert datos["um_ssa_na"] == Decimal(2)
    assert len(avisos) == 1
    assert "9" in avisos[0]
    with pytest.raises(ArchivoInvalido):
        leer_extracto_clues(_clues(("32", "SSA", "1", "1", "-1")), "32")
    with pytest.raises(ArchivoInvalido):
        leer_extracto_clues(_clues(("32", "SSA", "1", "1", "x")), "32")
    with pytest.raises(ArchivoInvalido):
        leer_extracto_clues(_clues(("14", "SSA", "1", "1", "1")), "32")
    with pytest.raises(ArchivoInvalido):
        leer_extracto_clues([], "32")
    with pytest.raises(ArchivoInvalido):
        leer_extracto_clues([{"cve_ent": "32"}], "32")


def _centros(*filas: tuple[str, str, str, str, str]) -> list[dict[str, str]]:
    return [dict(zip(COLUMNAS_CENTROS, f, strict=True)) for f in filas]


def test_leer_centros_cuenta_escuelas_y_planteles_por_subcontrol() -> None:
    filas = _centros(
        ("ZACATECAS", "escuela", "público", "Estatal", "5"),
        ("Zacatecas", "plantel (media superior)", "público", "Autónomo", "2"),
        ("ZACATECAS", "escuela", "público", "Federal Transferido-estatal", "3"),
        ("ZACATECAS", "escuela", "privado", "Privado", "7"),
        ("ZACATECAS", "escuela", "público", "Rara", "1"),
        ("ZACATECAS", "biblioteca", "público", "Federal", "40"),  # otro tipo: fuera
        ("DURANGO", "escuela", "público", "Estatal", "100"),  # otra entidad
    )
    datos, avisos = leer_extracto_centros(filas, "32")
    assert len(VARIABLES_CENTROS) == 9
    assert set(datos) == set(VARIABLES_CENTROS)
    assert datos["esc_estatal"] == Decimal(5)
    assert datos["esc_autonomo"] == Decimal(2)
    assert datos["esc_federal_transferido_estatal"] == Decimal(3)
    assert datos["esc_privado"] == Decimal(7)
    assert datos["esc_otros"] == Decimal(1)
    assert datos["esc_federal"] == Decimal(0)
    assert datos["esc_total"] == Decimal(18)
    assert len(avisos) == 1
    assert "Rara" in avisos[0]


def test_leer_centros_errores() -> None:
    with pytest.raises(ArchivoInvalido):
        leer_extracto_centros(_centros(("DURANGO", "escuela", "p", "Estatal", "1")), "32")
    with pytest.raises(ArchivoInvalido):
        leer_extracto_centros(_centros(("ZACATECAS", "escuela", "p", "Estatal", "uno")), "32")
    with pytest.raises(ArchivoInvalido):
        leer_extracto_centros([{"entidad": "ZACATECAS"}], "32")
    with pytest.raises(ArchivoInvalido):
        leer_extracto_centros([], "32")


# ------------------------------------------------------------------------- con los archivos reales

DATOS = Path(os.environ.get("VETA_DATOS_PUBLICOS", "/no-existe"))
XLSX_CLUES = DATOS / "dgis/clues/ESTABLECIMIENTO_SALUD_202610.xlsx"
CSV_CENTROS = DATOS / "sep/catalogo_centros_trabajo_2026/cnct2026.csv"


@pytest.mark.skipif(not XLSX_CLUES.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_clues_real_cuadra_con_las_cifras_conocidas_de_zacatecas(tmp_path: Path) -> None:
    salida = tmp_path / "clues.csv"
    leidas, extracto = generar("clues", XLSX_CLUES, salida)
    print(f"CLUES sha256={sha256(XLSX_CLUES)} leidas={leidas} filas_extracto={len(extracto)}")
    with salida.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    assert sum(int(x["establecimientos"]) for x in filas) == leidas
    zac = [x for x in filas if x["cve_ent"] == "32"]
    total = sum(int(x["establecimientos"]) for x in zac)
    en_operacion = sum(int(x["establecimientos"]) for x in zac if x["cve_estatus"] == "1")
    privados = sum(
        int(x["establecimientos"]) for x in zac if x["cve_estatus"] == "1" and x["cve_institucion"] == "SMP"
    )
    assert total == 1431
    assert en_operacion == 761
    assert sum(int(x["establecimientos"]) for x in zac if x["cve_institucion"] == "SMP") == 215
    datos, avisos = leer_extracto_clues(filas, "32")
    assert datos["um_total"] == en_operacion - privados
    print("CLUES instituciones:", sorted({x["cve_institucion"] for x in zac}))
    print("CLUES niveles:", sorted({x["cve_nivel"] for x in zac}))
    print("CLUES avisos:", avisos)
    for v in VARIABLES_CLUES:
        print(f"CLUES {v} = {datos[v]}")


@pytest.mark.skipif(not CSV_CENTROS.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_centros_real_cuadra_con_las_cifras_conocidas_de_zacatecas(tmp_path: Path) -> None:
    salida = tmp_path / "centros.csv"
    leidas, extracto = generar("centros", CSV_CENTROS, salida)
    print(f"CENTROS sha256={sha256(CSV_CENTROS)} leidas={leidas} filas_extracto={len(extracto)}")
    with salida.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    assert sum(int(x["centros"]) for x in filas) == leidas
    zac = [x for x in filas if x["entidad"].upper() == "ZACATECAS"]
    assert sum(int(x["centros"]) for x in zac) == 7579
    assert sum(int(x["centros"]) for x in zac if x["tipo"] == "escuela") == 5360
    assert sum(int(x["centros"]) for x in zac if x["tipo"] == "plantel (media superior)") == 311
    datos, avisos = leer_extracto_centros(filas, "32")
    assert datos["esc_total"] == Decimal(5360 + 311)
    print("CENTROS subcontroles:", sorted({x["subcontrol"] for x in zac}))
    print("CENTROS avisos:", avisos)
    for v in VARIABLES_CENTROS:
        print(f"CENTROS {v} = {datos[v]}")
