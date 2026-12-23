"""Integración: procesador de la lista nominal por sección y sexo del DERFE (INE, corte 3 jul 2025) con un
libro sintético que copia el original: una hoja, el encabezado en la fila 1 con saltos de línea, una fila de
residentes en el extranjero (sección 0), las secciones y una fila final «TOTALES». Las columnas de padrón
vienen en el libro, pero no se leen (R1): no están en `campos_permitidos`.

El original se revisó el 4 nov 2026 (sesión 3): 1,790 secciones de Zacatecas, ninguna repetida; la lista
nominal suma 1,273,555 (con 26,181 en el extranjero) y en todas las secciones es la suma por sexo.
"""

import csv
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from django.apps import apps
from django.db import transaction

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.derfe import CONJUNTO_LISTA_NOMINAL, ProcesadorListaNominal
from veta.ingesta.adaptadores.orm.consultas import LectorTerritorioPlataOrm
from veta.ingesta.adaptadores.orm.plata_derfe import ListaNominalSeccionIne
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import RUTA_CONJUNTOS, cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import registrar_version

MarcaCalidad = apps.get_model("ingesta", "MarcaCalidad")
DATOS = Path(__file__).resolve().parents[1] / "datos"


def _encabezados() -> list[str]:
    lineas = (DATOS / "encabezados_derfe_sexo.txt").read_text(encoding="utf-8").splitlines()
    return [linea for linea in lineas if linea and not linea.startswith("#")]


def _fila(seccion: int, hombres: int, mujeres: int, **datos: Any) -> list[Any]:
    fila: dict[str, Any] = {
        "CLAVE ENTIDAD": 32,
        "NOMBRE ENTIDAD": "ZACATECAS",
        "CLAVE DISTRITO": 1,
        "CABECERA DISTRITAL": "FRESNILLO   ",
        "CLAVE MUNICIPIO": 9,
        "NOMBRE MUNICIPIO": "CHALCHIHUITES",
        "SECCION": seccion,
        "PADRON HOMBRES": hombres + 10,
        "PADRON MUJERES": mujeres + 10,
        "PADRON NO BINARIO": 0,
        "PADRON ELECTORAL": hombres + mujeres + 20,
        "LISTA HOMBRES": hombres,
        "LISTA MUJERES": mujeres,
        "LISTA NO BINARIO": 0,
        "LISTA NOMINAL": hombres + mujeres,
    }
    fila.update(datos)
    return [fila.get(c) for c in _encabezados()]


def libro(ruta: Path, filas: list[list[Any]] | None = None) -> Path:
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "pdln_edms_sexo_20250703"
    hoja.append([c.replace("LISTA ", "LISTA\n").replace("CLAVE ", "CLAVE\n") for c in _encabezados()])
    extranjero = _fila(0, 14443, 11738, **{"NOMBRE ENTIDAD": "RESIDENTES EXTRANJERO", "CLAVE DISTRITO": 0})
    for fila in filas if filas is not None else [extranjero, _fila(114, 296, 283), _fila(115, 337, 319)]:
        hoja.append(fila)
    hoja.append(["TOTALES", None, None, None, None, None, None, 1, 2, 3, 4, 5, 6, 7, 8])
    libro.save(ruta)
    return ruta


def test_el_nombre_del_conjunto_coincide_con_el_catalogo() -> None:
    with RUTA_CONJUNTOS.open(encoding="utf-8", newline="") as archivo:
        nombres = {(f["fuente"], f["nombre"]) for f in csv.DictReader(archivo)}
    assert CONJUNTO_LISTA_NOMINAL in nombres


def test_lee_secciones_y_extranjero_sin_padron(tmp_path: Path) -> None:
    lote = ProcesadorListaNominal().leer(libro(tmp_path / "l.xlsx"))
    assert lote.incidencias == []
    assert lote.filas_leidas == 3  # la fila de totales no cuenta
    valores = [f.valores for f in lote.filas]
    assert [(v["seccion"], v["total"], v["hombres"], v["mujeres"], v["no_binario"]) for v in valores] == [
        (None, 26181, 14443, 11738, 0),
        (114, 579, 296, 283, 0),
        (115, 656, 337, 319, 0),
    ]
    assert (valores[1]["cve_ent"], valores[1]["distrito_federal"], valores[1]["cve_mun_ine"]) == ("32", 1, 9)
    assert lote.filas[1].cvegeo == "32"
    # El padrón nunca se lee (R1).
    assert not any("PADRON" in c for c in lote.originales[3])


def test_reglas(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    filas = [
        _fila(114, 296, 283),
        _fila(116, 10, 10, **{"LISTA NOMINAL": 21}),  # no suma por sexo: pasa con marca
        _fila(117, 5, 5, **{"CLAVE ENTIDAD": 1}),  # otra entidad: no se guarda
        _fila(118, 5, -1),  # negativo: se detiene
        _fila(119, 1, 1),
        _fila(119, 1, 1),  # copia idéntica: se detienen las dos
    ]
    lote = ProcesadorListaNominal().leer(libro(tmp_path / "l.xlsx", filas))
    reglas = {(i.fila, i.regla, i.accion.value) for i in lote.incidencias}
    assert (3, "suma_fuera_tolerancia", "marcar") in reglas
    assert (5, "valor_imposible", "detener") in reglas
    assert {(6, "registro_duplicado", "detener"), (7, "registro_duplicado", "detener")} <= reglas
    assert [f.valores["seccion"] for f in lote.filas if f.fila_origen not in {5, 6, 7}] == [114, 116]
    assert lote.filas_leidas == 5  # la de otra entidad no se lee


def test_sin_columna_de_lista_nominal_se_detiene(tmp_path: Path) -> None:
    libro_ = openpyxl.Workbook()
    libro_.active.append([c for c in _encabezados() if c != "LISTA NOMINAL"])
    ruta = tmp_path / "l.xlsx"
    libro_.save(ruta)
    lote = ProcesadorListaNominal().leer(ruta)
    assert {(i.regla, i.columna) for i in lote.incidencias} == {("columna_faltante", "LISTA NOMINAL")}


@pytest.mark.django_db(transaction=True)
def test_de_la_entrada_a_plata(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    fuente, nombre = CONJUNTO_LISTA_NOMINAL
    ficha = {
        "fuente": fuente,
        "conjunto": nombre,
        "version": "pdln_edms_sexo_20250703",
        "licencia": "Libre uso: términos y condiciones del INE",
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-11-02",
        "fecha_corte": "2025-07-03",
    }
    registro = registrar_version(
        libro(tmp_path / "DatosAbiertos-derfe-pdln_edms_sexo_20250703.xlsx"),
        ficha,
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(tmp_path / "bronce"),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert registro.version_id is not None, registro.incidencias

    resultado = procesar(registro.version_id)

    assert resultado.estado == "completa", resultado
    assert list(ListaNominalSeccionIne.objects.order_by("fila_origen").values_list("seccion", "total")) == [
        (None, 26181),
        (114, 579),
        (115, 656),
    ]
    lector = LectorTerritorioPlataOrm()
    assert lector.es_lista_nominal(registro.version_id)
    assert not lector.es_computos_ieez(registro.version_id)
    leidas = lector.lista_nominal(registro.version_id)
    assert [(s.cve_ent, s.seccion, s.total, s.hombres, s.mujeres, s.no_binario) for s in leidas] == [
        ("32", None, 26181, 14443, 11738, 0),
        ("32", 114, 579, 296, 283, 0),
        ("32", 115, 656, 337, 319, 0),
    ]
    assert not MarcaCalidad.objects.exists()
