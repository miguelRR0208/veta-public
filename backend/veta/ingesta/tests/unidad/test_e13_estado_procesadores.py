"""E13, sesión 4 (segunda tanda): los procesadores de los extractos de CLUES y de centros de trabajo, y la
marca `suma_fuera_tolerancia` de la EFIPEM y del IMSS. Extractos inventados: ningún nombre ni dato personal.
"""

import csv
import io
import zipfile
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from veta.ingesta.adaptadores.conjuntos.estado import (
    CONJUNTO_CENTROS,
    CONJUNTO_CLUES,
    ProcesadorCentrosTrabajo,
    ProcesadorClues,
    ProcesadorEfipem,
)
from veta.ingesta.adaptadores.conjuntos.estatales import ProcesadorImss
from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.estado_catalogos import (
    COLUMNAS_CENTROS,
    COLUMNAS_CLUES,
    VARIABLES_CENTROS,
    VARIABLES_CLUES,
)
from veta.ingesta.dominio.reglas import Accion
from veta.ingesta.puertos.plata import Lote


@pytest.fixture(autouse=True)
def _entidad(settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]


def _csv(
    ruta: Path, columnas: tuple[str, ...], filas: Sequence[tuple[str, ...]], codificacion: str = "utf-8"
) -> Path:
    salida = io.StringIO()
    w = csv.writer(salida, lineterminator="\n")
    w.writerow(columnas)
    w.writerows(filas)
    ruta.write_bytes(salida.getvalue().encode(codificacion))
    return ruta


def _valores(lote: Lote) -> dict[str, Decimal]:
    return {v: valor for f in lote.filas for v, valor in f.valores["valores"].items()}


def _detenido(lote: Lote) -> bool:
    return not lote.filas and any(i.accion is Accion.DETENER for i in lote.incidencias)


# ------------------------------------------------------------------------------------------- CLUES

FILAS_CLUES = [
    ("32", "IMB", "1", "1", "10"),
    ("32", "SSA", "1", "2", "3"),
    ("32", "SMP", "1", "1", "99"),  # privado: no cuenta
    ("32", "SSA", "3", "1", "50"),  # fuera de operación: no cuenta
    ("32", "SDN", "1", "3", "2"),
    ("14", "IMB", "1", "1", "77"),  # otra entidad
]


def test_clues_guarda_una_fila_por_variable_sin_fecha_en_las_dimensiones(tmp_path: Path) -> None:
    lote = ProcesadorClues().leer(_csv(tmp_path / "clues.csv", COLUMNAS_CLUES, FILAS_CLUES))
    assert not lote.incidencias
    assert [f.cvegeo for f in lote.filas] == ["32"] * len(VARIABLES_CLUES)
    assert [f.fila_origen for f in lote.filas] == list(range(1, len(VARIABLES_CLUES) + 1))
    # Foto a la fecha de corte: sin `fecha` ni `inicio`, `consolidar_tabular` usa el corte de la versión.
    assert all(f.valores["dimensiones"] == {} for f in lote.filas)
    valores = _valores(lote)
    assert set(valores) == set(VARIABLES_CLUES)
    assert valores["um_imb_n1"] == Decimal(10)
    assert valores["um_ssa_n2"] == Decimal(3)
    assert valores["um_otras_n3"] == Decimal(2)
    assert valores["um_dif_na"] == Decimal(0)  # cero es un hecho: la fila existe
    assert valores["um_total"] == Decimal(15)


def test_clues_acepta_bom_y_cp1252(tmp_path: Path) -> None:
    con_bom = tmp_path / "bom.csv"
    _csv(con_bom, COLUMNAS_CLUES, FILAS_CLUES)
    con_bom.write_bytes(b"\xef\xbb\xbf" + con_bom.read_bytes())
    assert _valores(ProcesadorClues().leer(con_bom))["um_total"] == Decimal(15)
    ansi = _csv(tmp_path / "ansi.csv", COLUMNAS_CLUES, [("32", "ñ", "1", "1", "4")], "cp1252")
    lote = ProcesadorClues().leer(ansi)
    assert _valores(lote)["um_otras_n1"] == Decimal(4)  # institución desconocida: va a «otras»


def test_clues_un_nivel_inesperado_pasa_con_aviso_que_marca(tmp_path: Path) -> None:
    lote = ProcesadorClues().leer(_csv(tmp_path / "c.csv", COLUMNAS_CLUES, [("32", "SSA", "1", "9", "2")]))
    assert _valores(lote)["um_ssa_na"] == Decimal(2)
    assert [i.accion for i in lote.incidencias] == [Accion.MARCAR]
    assert "9" in lote.incidencias[0].detalle


@pytest.mark.parametrize(
    "filas",
    [
        [("14", "SSA", "1", "1", "5")],  # sin filas de la entidad
        [("32", "SSA", "1", "1", "cinco")],  # conteo ilegible
        [],  # sin filas
    ],
)
def test_clues_que_no_cuadra_se_detiene(tmp_path: Path, filas: Sequence[tuple[str, ...]]) -> None:
    assert _detenido(ProcesadorClues().leer(_csv(tmp_path / "c.csv", COLUMNAS_CLUES, filas)))


def test_clues_con_una_columna_de_menos_se_detiene_y_dice_cual(tmp_path: Path) -> None:
    ruta = _csv(tmp_path / "c.csv", COLUMNAS_CLUES[:-1], [("32", "SSA", "1", "1")])
    lote = ProcesadorClues().leer(ruta)
    assert _detenido(lote) and "establecimientos" in lote.incidencias[0].detalle


def test_clues_un_archivo_que_no_existe_o_no_es_texto_se_detiene(tmp_path: Path) -> None:
    assert _detenido(ProcesadorClues().leer(tmp_path / "no-existe.csv"))
    binario = tmp_path / "raro.csv"
    binario.write_bytes(b"\x81\x8d\x8f\x90\x9d")  # ni UTF-8 ni cp1252
    assert _detenido(ProcesadorClues().leer(binario))


# ------------------------------------------------------------------------------------------ centros

FILAS_CENTROS = [
    ("ZACATECAS", "escuela", "público", "Estatal", "5"),
    ("ZACATECAS", "plantel (media superior)", "público", "Autónomo", "2"),
    ("ZACATECAS", "escuela", "privado", "Privado", "7"),
    ("ZACATECAS", "biblioteca", "público", "Federal", "40"),  # otro tipo: no cuenta
    ("DURANGO", "escuela", "público", "Estatal", "100"),  # otra entidad
]


def test_centros_guarda_una_fila_por_variable_sin_fecha(tmp_path: Path) -> None:
    lote = ProcesadorCentrosTrabajo().leer(_csv(tmp_path / "t.csv", COLUMNAS_CENTROS, FILAS_CENTROS))
    assert not lote.incidencias
    assert all(f.valores["dimensiones"] == {} and f.cvegeo == "32" for f in lote.filas)
    valores = _valores(lote)
    assert set(valores) == set(VARIABLES_CENTROS)
    assert (valores["esc_estatal"], valores["esc_autonomo"], valores["esc_privado"]) == (5, 2, 7)
    assert valores["esc_otros"] == Decimal(0)
    assert valores["esc_total"] == Decimal(14)


def test_centros_un_subcontrol_desconocido_va_a_otros_con_aviso(tmp_path: Path) -> None:
    ruta = _csv(tmp_path / "t.csv", COLUMNAS_CENTROS, [("ZACATECAS", "escuela", "x", "Rara", "3")])
    lote = ProcesadorCentrosTrabajo().leer(ruta)
    assert _valores(lote)["esc_otros"] == Decimal(3)
    assert [i.accion for i in lote.incidencias] == [Accion.MARCAR] and "Rara" in lote.incidencias[0].detalle


def test_centros_sin_la_entidad_o_sin_una_columna_se_detiene(tmp_path: Path) -> None:
    sin_entidad = _csv(tmp_path / "a.csv", COLUMNAS_CENTROS, [("DURANGO", "escuela", "p", "Estatal", "1")])
    assert _detenido(ProcesadorCentrosTrabajo().leer(sin_entidad))
    sin_columna = _csv(tmp_path / "b.csv", COLUMNAS_CENTROS[:-1], [("ZACATECAS", "escuela", "p", "Estatal")])
    lote = ProcesadorCentrosTrabajo().leer(sin_columna)
    assert _detenido(lote) and "centros" in lote.incidencias[0].detalle


def test_los_conjuntos_y_las_versiones_de_los_procesadores() -> None:
    assert CONJUNTO_CLUES[0] == "F-30" and CONJUNTO_CENTROS[0] == "F-31"
    assert (ProcesadorClues.version, ProcesadorCentrosTrabajo.version) == ("clues-1", "centros-1")
    assert (ProcesadorEfipem.version, ProcesadorImss.version) == ("efipem-3", "imss-3")


# --------------------------------------------------------------- marca `suma_fuera_tolerancia` ligada


def _marcas_por_variable(lote: Lote) -> dict[str, tuple[str, ...]]:
    """Lo que `procesar_version` guarda: las marcas por (fila, columna); solo las ligadas a una variable
    viajan a oro."""
    veredicto = reglas.resumir(lote.incidencias)
    return {columna: tipos for (_, columna), tipos in veredicto.marcas.items() if columna}


def test_efipem_con_el_total_fuera_de_control_marca_su_variable(tmp_path: Path) -> None:
    salida = io.StringIO()
    w = csv.writer(salida, lineterminator="\n")
    w.writerow(
        ["ANIO", "CVEGEO", "CVE_ENT", "TEMA", "CATEGORIA", "DESCRIPCION_CATEGORIA", "VALOR", "ESTATUS"]
    )
    for tema, categoria, descripcion, valor in [
        ("Ingresos", "Tema", "Total de ingresos", 1_000_000_000),
        ("Ingresos", "Capítulo", "Impuestos", 100_000_000),
        ("Ingresos", "Capítulo", "Participaciones federales", 500_000_000),
        ("Egresos", "Tema", "Total de egresos", 1_000_000_000),
        ("Egresos", "Capítulo", "Deuda pública", 1_000_000_000),
    ]:
        w.writerow([2024, "32", "32", tema, categoria, descripcion, valor, "Cifras Definitivas"])
    ruta = tmp_path / "efipem.zip"
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("conjunto_de_datos/efipem_estatal_anual_tr_cifra_2024.csv", salida.getvalue())
    lote = ProcesadorEfipem().leer(ruta)
    assert not _detenido(lote)
    # El total publicado (1,000) no es la suma de sus capítulos (600): la diferencia es de 400.
    assert _marcas_por_variable(lote) == {"ing_total": (reglas.SUMA_FUERA_TOLERANCIA,)}
    incidencia = next(i for i in lote.incidencias if i.regla == reglas.SUMA_FUERA_TOLERANCIA)
    assert incidencia.marca == reglas.SUMA_FUERA_TOLERANCIA and "400" in incidencia.detalle


def test_imss_con_el_total_fuera_de_control_marca_su_variable(tmp_path: Path) -> None:
    libro = openpyxl.Workbook()
    i1 = libro.active
    assert i1 is not None
    i1.title = "I.1"
    for fila in [
        ("Cuadro No. I.1",),
        ("OOAD", "2024", None, None, None, None, "2025", None, None, None, None),
        ("Zacatecas", 180000, 150000, 29000, 1000, None, 191155, 159830, 28129, 960, None),
    ]:
        i1.append(fila)
    i2 = libro.create_sheet("I.2")
    i2.append(("OOAD", "2024", "2025"))
    i2.append(("     Zacatecas", 180000, 191000))  # 2025 no coincide: 155 puestos de diferencia
    ruta = tmp_path / "imss.xlsx"
    libro.save(ruta)
    lote = ProcesadorImss().leer(ruta)
    assert not _detenido(lote)
    assert _marcas_por_variable(lote) == {"puestos_afiliados": (reglas.SUMA_FUERA_TOLERANCIA,)}
    assert [f.fila_origen for f in lote.filas if f.valores["valores"]["puestos_afiliados"] == 191155] == [
        next(i.fila for i in lote.incidencias if i.fila is not None)
    ]
