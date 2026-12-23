"""Integración: procesador de los cómputos por casilla del IEEZ 2021 con un libro sintético que copia el
original: tres hojas (gubernatura, diputaciones y ayuntamientos) con el título en la fila 1, los encabezados
reales en la 2 (de `tests/datos`) y casillas inventadas.

El original se revisó aparte el 4 nov 2026 (sesión 2): ninguna celda de votos vacía ni con texto; 226 casillas
de ayuntamientos y 4 de diputaciones cuyas partes no suman el total; sección 194, extraordinarias 1 y 2,
repetidas en ayuntamientos.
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
from veta.ingesta.adaptadores.conjuntos.ieez import (
    CONJUNTO_IEEZ_2021,
    FILAS_POR_HOJA,
    ProcesadorComputos2021,
)
from veta.ingesta.adaptadores.orm.plata_ieez import ComputoCasillaIeez
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import RUTA_CONJUNTOS, cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import registrar_version

OutboxOrm = apps.get_model("plataforma", "OutboxOrm")
MarcaCalidad = apps.get_model("ingesta", "MarcaCalidad")
Validacion = apps.get_model("ingesta", "Validacion")
DATOS = Path(__file__).resolve().parents[1] / "datos"

HOJAS = {
    "20210720_1830_COMP_GOB_Zac": ("encabezados_ieez2021_gob.txt", 10),
    "20210722_2135_COMP_DIP_Zac": ("encabezados_ieez2021_dip.txt", 12),
    "20210720_1830_COMP_AYU_Zac": ("encabezados_ieez2021_ayu.txt", 11),
}
_IDENTIFICACION = {
    "ID_ESTADO",
    "NOMBRE_ESTADO",
    "ID_DISTRITO_LOCAL",
    "CABECERA_DISTRITAL_LOCAL",
    "ID_MUNICIPIO_LOCAL",
    "MUNICIPIO_LOCAL",
    "SECCION",
    "ID_CASILLA",
    "TIPO_CASILLA",
    "EXT_CONTIGUA",
    "ID_TIPO_CANDIDATURA",
    "ESTATUS_ACTA",
    "CASILLA_INSTALADA",
    "ESTATUS_PAQUETE",
    "ID_INCIDENTE",
    "NUM_ACTA_IMPRESO",
    "LISTA_NOMINAL_CASILLA",
    "NUMERO_VOTOS_VALIDOS",
    "TOTAL_VOTOS",
    "NUM_BOLETAS_RECIBIDAS",
    "NUM_BOLETAS_SOBRANTES",
    "NUM_ESCRITOS",
    "BOLETAS_OTRA_ELECCION",
}


def _encabezados(archivo: str) -> list[str]:
    lineas = (DATOS / archivo).read_text(encoding="utf-8").splitlines()
    return [linea for linea in lineas if linea and not linea.startswith("#")]


def _casilla(encabezados: list[str], candidatura: int, **datos: Any) -> list[Any]:
    """Una fila del acta: votos en cero salvo los dados; el total es la suma salvo que se dé otro."""
    fila: dict[str, Any] = {c: 0 for c in encabezados if c not in _IDENTIFICACION}
    fila.update(
        {
            "ID_ESTADO": 32,
            "NOMBRE_ESTADO": "NO SE LEE",
            "ID_DISTRITO_LOCAL": 1,
            "CABECERA_DISTRITAL_LOCAL": "NO SE LEE",
            "ID_MUNICIPIO_LOCAL": 10,
            "MUNICIPIO_LOCAL": "MUNICIPIO A",
            "SECCION": 100,
            "ID_CASILLA": 1,
            "TIPO_CASILLA": "B",
            "EXT_CONTIGUA": 0,
            "ID_TIPO_CANDIDATURA": candidatura,
            "ESTATUS_ACTA": 1,
            "CASILLA_INSTALADA": "SI",
            "ID_INCIDENTE": 5.3,
            "LISTA_NOMINAL_CASILLA": 600,
            "NUMERO_VOTOS_VALIDOS": 999,
        }
    )
    fila.update(datos)
    if "TOTAL_VOTOS" not in datos:
        fila["TOTAL_VOTOS"] = sum(
            v for c, v in fila.items() if c not in _IDENTIFICACION and isinstance(v, int)
        )
    return [fila.get(c) for c in encabezados]


def libro_2021(ruta: Path, casillas: dict[str, list[dict[str, Any]]] | None = None) -> Path:
    """Libro con las tres hojas. Por omisión, una casilla básica por hoja."""
    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    for nombre, (archivo, candidatura) in HOJAS.items():
        encabezados = _encabezados(archivo)
        hoja = libro.create_sheet(nombre)
        hoja.append(["   CÓMPUTO DE LA ELECCIÓN PROCESO 2020-2021"])
        hoja.append(encabezados)
        for datos in (casillas or {}).get(nombre, [{"PAN": 3, "PRI": 2}]):
            hoja.append(_casilla(encabezados, int(datos.pop("_candidatura", candidatura)), **datos))
    libro.save(ruta)
    return ruta


GOB, DIP, AYU = HOJAS


def _fila(hoja: str, fila_excel: int) -> int:
    return (list(HOJAS).index(hoja) + 1) * FILAS_POR_HOJA + fila_excel


def test_el_nombre_del_conjunto_coincide_con_el_catalogo() -> None:
    with RUTA_CONJUNTOS.open(encoding="utf-8", newline="") as archivo:
        nombres = {(f["fuente"], f["nombre"]) for f in csv.DictReader(archivo)}
    assert CONJUNTO_IEEZ_2021 in nombres


def test_lee_las_tres_hojas_solo_con_columnas_permitidas(tmp_path: Path) -> None:
    lote = ProcesadorComputos2021().leer(libro_2021(tmp_path / "c.xlsx"))
    assert lote.incidencias == []
    assert lote.filas_leidas == 3
    assert [(f.valores["cargo"], f.fila_origen) for f in lote.filas] == [
        ("gubernatura", _fila(GOB, 3)),
        ("diputacion", _fila(DIP, 3)),
        ("ayuntamiento", _fila(AYU, 3)),
    ]
    gob = lote.filas[0].valores
    assert gob["votos"]["PAN"] == 3
    assert gob["votos"]["PT-PVEM-MORENA- NAZ"] == 0  # el encabezado se guarda tal cual
    assert set(gob["votos"]) >= {"NUM_VOTOS_NULOS", "NO_REGISTRADOS", "PL_X", "CAND_IND_X"}
    assert not set(gob["votos"]) & _IDENTIFICACION
    assert (gob["seccion"], gob["tipo_casilla"], gob["principio"], gob["total_votos"]) == (100, "B", "mr", 5)
    assert (gob["lista_nominal"], gob["instalada"], gob["estatus_acta"], gob["municipio_ieez"]) == (
        600,
        True,
        "1",
        "MUNICIPIO A",
    )
    assert lote.filas[0].cvegeo == "32"
    # Lo que no está en campos_permitidos no se lee ni llega a la cuarentena.
    original = lote.originales[_fila(GOB, 3)]
    assert "NOMBRE_ESTADO" not in original
    assert "NUMERO_VOTOS_VALIDOS" not in original
    assert "CAND_IND_3" in lote.filas[2].valores["votos"]


def test_reglas_de_cada_casilla(tmp_path: Path) -> None:
    casillas: dict[str, list[dict[str, Any]]] = {
        GOB: [
            {"PAN": 3},
            # VOTOMEX: «B» con sección 0 y candidatura 9.
            {"SECCION": 0, "_candidatura": 9, "PAN": 1},
            # Las partes no suman el total: pasa con marca.
            {"SECCION": 101, "PAN": 4, "TOTAL_VOTOS": 5},
            # «Ilegible»: 0 con marca.
            {"SECCION": 102, "PRI": "Ilegible", "PAN": 2},
        ],
        DIP: [
            # Acta de RP de una especial.
            {"TIPO_CASILLA": "S", "_candidatura": 13, "PAN": 1},
            # Candidatura de otra hoja: se detiene.
            {"_candidatura": 11},
            # Sin total: se detiene.
            {"TOTAL_VOTOS": None},
        ],
        AYU: [
            # Copias idénticas: se detienen las dos.
            {"SECCION": 194, "TIPO_CASILLA": "E", "ID_CASILLA": 1, "PAN": 1},
            {"SECCION": 194, "TIPO_CASILLA": "E", "ID_CASILLA": 1, "PAN": 1},
            # Tipo con espacios sueltos, contigua de extraordinaria y texto con número.
            {"SECCION": 194, "TIPO_CASILLA": " E ", "ID_CASILLA": 2, "EXT_CONTIGUA": 1, "PAN": "7"},
            # Tipo desconocido y voto negativo: se detiene.
            {"TIPO_CASILLA": "X"},
            {"PAN": -1, "TOTAL_VOTOS": 0},
            # Mismo número y contenido distinto (Fresnillo, sección 194): casillas distintas, pasan con marca.
            {"SECCION": 195, "TIPO_CASILLA": "E", "ID_CASILLA": 2, "PAN": 3},
            {"SECCION": 195, "TIPO_CASILLA": "E", "ID_CASILLA": 2, "PAN": 4},
        ],
    }
    lote = ProcesadorComputos2021().leer(libro_2021(tmp_path / "c.xlsx", casillas))
    por_fila = {f.fila_origen: f.valores for f in lote.filas}
    reglas = {(i.fila, i.regla, i.accion.value) for i in lote.incidencias}

    assert por_fila[_fila(GOB, 4)]["seccion"] is None
    assert (_fila(GOB, 5), "suma_fuera_tolerancia", "marcar") in reglas
    assert por_fila[_fila(GOB, 5)]["total_votos"] == 5
    assert (_fila(GOB, 6), "valor_ilegible", "marcar") in reglas
    assert por_fila[_fila(GOB, 6)]["votos"]["PRI"] == 0

    assert por_fila[_fila(DIP, 3)]["principio"] == "rp"
    assert (_fila(DIP, 4), "valor_fuera_catalogo", "detener") in reglas
    assert (_fila(DIP, 5), "valor_imposible", "detener") in reglas

    assert (_fila(AYU, 3), "registro_duplicado", "detener") in reglas
    assert (_fila(AYU, 4), "registro_duplicado", "detener") in reglas
    extraordinaria = por_fila[_fila(AYU, 5)]
    assert (extraordinaria["tipo_casilla"], extraordinaria["ext_contigua"]) == ("E", 1)
    assert extraordinaria["votos"]["PAN"] == 7
    assert (_fila(AYU, 6), "valor_fuera_catalogo", "detener") in reglas
    assert (_fila(AYU, 7), "valor_imposible", "detener") in reglas
    for fila in (_fila(AYU, 8), _fila(AYU, 9)):
        assert (fila, "registro_duplicado", "marcar") in reglas
        assert fila in por_fila
    marca = next(i for i in lote.incidencias if i.fila == _fila(AYU, 8))
    assert (marca.marca, marca.columna) == ("identificador_repetido", None)

    detenidas = {i.fila for i in lote.incidencias if i.accion.value == "detener"}
    assert detenidas == {
        _fila(DIP, 4),
        _fila(DIP, 5),
        _fila(AYU, 3),
        _fila(AYU, 4),
        _fila(AYU, 6),
        _fila(AYU, 7),
    }


def test_una_hoja_desconocida_detiene_el_archivo(tmp_path: Path) -> None:
    ruta = libro_2021(tmp_path / "c.xlsx")
    libro = openpyxl.load_workbook(ruta)
    libro.create_sheet("Notas").append(["NOTA", "DEL", "IEEZ"])
    libro.save(ruta)
    (incidencia,) = ProcesadorComputos2021().leer(ruta).incidencias
    assert (incidencia.regla, incidencia.alcance.value) == ("formato_no_admitido", "archivo")
    assert "Notas" in incidencia.detalle


def test_una_columna_de_identificacion_faltante_detiene_el_archivo(tmp_path: Path) -> None:
    def sin_seccion() -> list[str]:
        return [c for c in _encabezados("encabezados_ieez2021_gob.txt") if c != "SECCION"]

    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "20210720_1830_COMP_GOB_Zac"
    hoja.append(["Título"])
    hoja.append(sin_seccion())
    ruta = tmp_path / "c.xlsx"
    libro.save(ruta)
    lote = ProcesadorComputos2021().leer(ruta)
    assert {(i.regla, i.columna) for i in lote.incidencias} == {("columna_faltante", "SECCION")}


@pytest.mark.django_db(transaction=True)
def test_de_la_entrada_a_plata(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    casillas: dict[str, list[dict[str, Any]]] = {
        GOB: [{"PAN": 3}, {"SECCION": 101, "PAN": 4, "TOTAL_VOTOS": 5}],
        DIP: [{"PAN": 1}],
        AYU: [
            {"SECCION": 194, "TIPO_CASILLA": "E", "ID_CASILLA": 1},
            {"SECCION": 194, "TIPO_CASILLA": "E", "ID_CASILLA": 1},
        ],
    }
    fuente, nombre = CONJUNTO_IEEZ_2021
    ficha = {
        "fuente": fuente,
        "conjunto": nombre,
        "version": "computo_eleccion_pe2020-2021",
        "licencia": "Libre uso: Reglamento de Transparencia del IEEZ",
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-10-30",
    }
    registro = registrar_version(
        libro_2021(tmp_path / "computo_eleccion_pe2020-2021.xlsx", casillas),
        ficha,
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(tmp_path / "bronce"),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert registro.version_id is not None, registro.incidencias

    resultado = procesar(registro.version_id)

    assert resultado.estado == "parcial", resultado
    assert resultado.carga is not None
    assert (
        resultado.carga.filas_leidas,
        resultado.carga.filas_cargadas,
        resultado.carga.filas_detenidas,
    ) == (
        5,
        3,
        2,
    )
    guardadas = list(ComputoCasillaIeez.objects.order_by("fila_origen"))
    assert [(c.cargo, c.total_votos) for c in guardadas] == [
        ("gubernatura", 3),
        ("gubernatura", 5),
        ("diputacion", 1),
    ]
    assert guardadas[0].votos["PAN"] == 3
    marca = MarcaCalidad.objects.get()
    assert (marca.tabla, marca.fila_id, marca.columna, marca.tipo_id) == (
        "plata.ieez_computo_casilla",
        guardadas[1].pk,
        "TOTAL_VOTOS",
        "suma_fuera_tolerancia",
    )
    assert Validacion.objects.filter(regla_id="registro_duplicado").count() == 2
    assert OutboxOrm.objects.filter(evento="plata.conjunto_validado").count() == 1
