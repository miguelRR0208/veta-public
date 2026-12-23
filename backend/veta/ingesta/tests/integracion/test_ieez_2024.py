"""Integración: procesador de los cómputos por casilla del IEEZ 2024 con un libro sintético que copia el
original: hoja `AYUNTAMIENTOS` con el título en las filas 1 y 2 y el encabezado en la 3; hoja `DIPUTACIONES`
con una fila vacía más y el encabezado en la 4; saltos de línea dentro de algunos nombres; dos filas vacías y
las dos notas al pie al final. Encabezados reales (de `tests/datos`) y casillas inventadas.

El original se revisó aparte el 4 nov 2026 (sesión 3): las celdas de votos vacías vienen como texto vacío
(la opción no compitió); las casillas anuladas por el TRIJEZ llevan «*» en `SECCIÓN` («* 1036») y solo están
en ayuntamientos (la 1036 Contigua 2 sin votos ni total; la 1811 y la 1819 Básica con ceros); en diputaciones
la 1036 Contigua 2 viene sin votos ni total y sin marca; un «Ilegible» en `PT`; el voto anticipado no trae
sección (en diputaciones tampoco municipio); ninguna casilla repetida y todas las partes suman `VTOTAL`.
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
    CONJUNTO_IEEZ_2024,
    FILAS_POR_HOJA,
    ProcesadorComputos2024,
)
from veta.ingesta.adaptadores.orm.consultas import LectorTerritorioPlataOrm
from veta.ingesta.adaptadores.orm.plata_ieez import ComputoCasillaIeez
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import RUTA_CONJUNTOS, cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import registrar_version

OutboxOrm = apps.get_model("plataforma", "OutboxOrm")
MarcaCalidad = apps.get_model("ingesta", "MarcaCalidad")
Validacion = apps.get_model("ingesta", "Validacion")
DATOS = Path(__file__).resolve().parents[1] / "datos"

AYU, DIP = "AYUNTAMIENTOS", "DIPUTACIONES"
HOJAS = {
    AYU: ("encabezados_ieez2024_ayu.txt", ["CÓMPUTOS MUNICIPALES DE LA ELECCIÓN DE AYUNTAMIENTOS"]),
    DIP: ("encabezados_ieez2024_dip.txt", ["CÓMPUTOS DISTRITALES DE LA ELECCIÓN DE DIPUTACIONES"]),
}
# La fila del encabezado en Excel: 3 en ayuntamientos y 4 en diputaciones (una fila vacía más).
ENCABEZADO = {AYU: 3, DIP: 4}
_IDENTIFICACION = {
    "DISTRITO",
    "MUNICIPIO",
    "SECCIÓN",
    "CASILLA",
    "LISTA NOMINAL",
    "SOBRANTES",
    "PERSONAS QUE VOTARON",
    "REPRESENTANTES QUE VOTARON",
    "T VOTARON",
    "V SACADOS",
    "VTOTAL",
    "% DE VOTACIÓN",
}
_COMO_EN_EXCEL = {"LISTA NOMINAL": "LISTA\nNOMINAL", "PERSONAS QUE VOTARON": "PERSONAS QUE\nVOTARON"}
NOTAS = [
    ["Sin Dato", "Los campos en los que se encuentra la leyenda “sin dato”, se refiere a que no existe…"],
    ["*", "Casillas anuladas por el TRIJEZ"],
]


def _encabezados(archivo: str) -> list[str]:
    lineas = (DATOS / archivo).read_text(encoding="utf-8").splitlines()
    return [linea for linea in lineas if linea and not linea.startswith("#")]


def _casilla(encabezados: list[str], **datos: Any) -> list[Any]:
    """Una fila del acta: votos en cero salvo los dados; el total es la suma salvo que se dé otro."""
    fila: dict[str, Any] = {c: 0 for c in encabezados if c not in _IDENTIFICACION}
    fila.update(
        {
            "DISTRITO": "ZACATECAS I",
            "MUNICIPIO": "MUNICIPIO A",
            "SECCIÓN": 100,
            "CASILLA": "Básica",
            "LISTA NOMINAL": 600,
            "SOBRANTES": 250,
            "PERSONAS QUE VOTARON": "Sin Dato",
            "% DE VOTACIÓN": 0.5,
        }
    )
    fila.update(datos)
    if "VTOTAL" not in datos:
        fila["VTOTAL"] = sum(v for c, v in fila.items() if c not in _IDENTIFICACION and isinstance(v, int))
    return [fila.get(c) for c in encabezados]


def libro_2024(ruta: Path, casillas: dict[str, list[dict[str, Any]]] | None = None) -> Path:
    """Libro con las dos hojas. Por omisión, una casilla básica por hoja."""
    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    for nombre, (archivo, titulo) in HOJAS.items():
        encabezados = _encabezados(archivo)
        hoja = libro.create_sheet(nombre)
        hoja.append(titulo)
        hoja.append(["PROCESO ELECTORAL LOCAL 2023-2024"])
        if nombre == DIP:
            hoja.append([None])
        hoja.append([_COMO_EN_EXCEL.get(c, c) for c in encabezados])
        for datos in (casillas or {}).get(nombre, [{"PAN": 3, "PRI": 2}]):
            hoja.append(_casilla(encabezados, **datos))
        hoja.append([None])
        hoja.append([None])
        for nota in NOTAS:
            hoja.append(nota)
    libro.save(ruta)
    return ruta


def _fila(hoja: str, dato: int) -> int:
    """`fila_origen` de la casilla número `dato` (desde 1) de la hoja."""
    return (list(HOJAS).index(hoja) + 1) * FILAS_POR_HOJA + ENCABEZADO[hoja] + dato


def test_el_nombre_del_conjunto_coincide_con_el_catalogo() -> None:
    with RUTA_CONJUNTOS.open(encoding="utf-8", newline="") as archivo:
        nombres = {(f["fuente"], f["nombre"]) for f in csv.DictReader(archivo)}
    assert CONJUNTO_IEEZ_2024 in nombres


def test_lee_las_dos_hojas_solo_con_columnas_permitidas(tmp_path: Path) -> None:
    casillas: dict[str, list[dict[str, Any]]] = {
        AYU: [{"PAN": 3, "PRI": 2, "PVEM_MORENA": ""}],
        DIP: [{"DISTRITO": "TLALTENANGO DE SÁNCHEZ ROMÁN XVI", "SECCIÓN": 1820, "MORENA": 4}],
    }
    lote = ProcesadorComputos2024().leer(libro_2024(tmp_path / "c.xlsx", casillas))

    assert lote.incidencias == []
    assert lote.filas_leidas == 2  # las notas al pie no cuentan
    assert [(f.valores["cargo"], f.fila_origen) for f in lote.filas] == [
        ("ayuntamiento", _fila(AYU, 1)),
        ("diputacion", _fila(DIP, 1)),
    ]
    ayu = lote.filas[0].valores
    assert (ayu["proceso"], ayu["hoja"], ayu["fila_hoja"]) == ("2023-2024", AYU, 4)
    assert (ayu["distrito_local"], ayu["municipio_ieez"], ayu["seccion"]) == (None, "MUNICIPIO A", 100)
    assert (ayu["tipo_casilla"], ayu["principio"], ayu["anulada"]) == ("Básica", "mr", False)
    assert (ayu["lista_nominal"], ayu["total_votos"]) == (600, 5)
    assert (ayu["estatus_acta"], ayu["instalada"], ayu["id_municipio_ieez"]) == (None, None, None)
    assert (ayu["id_casilla"], ayu["ext_contigua"], ayu["id_tipo_candidatura"]) == (None, None, None)
    assert ayu["votos"]["PAN"] == 3
    assert ayu["votos"]["PVEM_MORENA"] is None  # vacía: no compitió
    assert set(ayu["votos"]) >= {"NOREG", "NULOS", "PAN_PRI_PRD"}
    assert not set(ayu["votos"]) & _IDENTIFICACION
    assert "CAND_IND_1" not in ayu["votos"]  # no está en la hoja de ayuntamientos
    assert lote.filas[0].cvegeo == "32"

    dip = lote.filas[1].valores
    assert (dip["distrito_local"], dip["seccion"], dip["fila_hoja"]) == (16, 1820, 5)
    assert dip["votos"]["CAND_IND_1"] == 0
    # Lo que no está en campos_permitidos no se lee ni llega a la cuarentena.
    original = lote.originales[_fila(AYU, 1)]
    assert {"SOBRANTES", "PERSONAS QUE VOTARON", "% DE VOTACIÓN"}.isdisjoint(original)
    assert original["LISTA NOMINAL"] == "600"


def test_reglas_de_cada_casilla(tmp_path: Path) -> None:
    sin_votos = {"PAN": None, "PRI": None, "MORENA": None, "NOREG": None, "NULOS": None, "VTOTAL": None}
    casillas: dict[str, list[dict[str, Any]]] = {
        AYU: [
            # 1. Anulada por el TRIJEZ sin votos ni total: pasa, marcada y sin votos.
            {"SECCIÓN": "* 1036", "CASILLA": "Contigua 2", **sin_votos},
            # 2. Anulada con ceros: también sin votos.
            {"SECCIÓN": "* 1811"},
            # 3. «Ilegible»: 0 con marca.
            {"SECCIÓN": 101, "PT": "Ilegible", "PAN": 2},
            # 4. Las partes no suman el total: pasa con marca.
            {"SECCIÓN": 102, "PAN": 4, "VTOTAL": 5},
            # 5. Voto anticipado: sin sección ni lista nominal.
            {"SECCIÓN": None, "LISTA NOMINAL": None, "CASILLA": "Voto Anticipado 1", "PAN": 1},
            # 6. Acta de RP en ayuntamientos: se detiene.
            {"SECCIÓN": 103, "CASILLA": "Especial RP"},
            # 7. Casilla que no es de voto anticipado y no trae sección: se detiene.
            {"SECCIÓN": None},
            # 8. Tipo de casilla desconocido: se detiene.
            {"SECCIÓN": 104, "CASILLA": "Móvil 1"},
            # 9 y 10. Repetidas: se detienen las dos.
            {"SECCIÓN": 194, "CASILLA": "Extraordinaria 1"},
            {"SECCIÓN": 194, "CASILLA": "Extraordinaria 1"},
            # 11. La misma casilla en otro municipio no es repetida.
            {"SECCIÓN": 194, "CASILLA": "Extraordinaria 1", "MUNICIPIO": "MUNICIPIO B"},
            # 12. Extraordinaria con contigua y sección como texto.
            {"SECCIÓN": "195", "CASILLA": "Extraordinaria 1 Contigua 2", "PAN": 7},
        ],
        DIP: [
            # 1. La 1036 Contigua 2: sin votos ni total y sin marca de anulada; se detiene.
            {"SECCIÓN": 1036, "CASILLA": "Contigua 2", **sin_votos},
            # 2. Acta de RP de una especial.
            {"CASILLA": "Especial RP", "PAN": 1},
            # 3. Distrito sin número romano: se detiene.
            {"DISTRITO": "ZACATECAS", "SECCIÓN": 101},
            # 4. Voto anticipado sin sección ni municipio.
            {"SECCIÓN": None, "MUNICIPIO": None, "CASILLA": "Voto Anticipado 1", "LISTA NOMINAL": None},
            # 5. Voto negativo: se detiene.
            {"SECCIÓN": 102, "PAN": -1, "VTOTAL": 0},
        ],
    }
    lote = ProcesadorComputos2024().leer(libro_2024(tmp_path / "c.xlsx", casillas))
    por_fila = {f.fila_origen: f.valores for f in lote.filas}
    reglas = {(i.fila, i.regla, i.accion.value) for i in lote.incidencias}

    for dato, seccion in ((1, 1036), (2, 1811)):
        anulada = por_fila[_fila(AYU, dato)]
        assert (anulada["anulada"], anulada["seccion"]) == (True, seccion)
        assert (anulada["votos"], anulada["total_votos"]) == ({}, None)
    assert not {i for i in lote.incidencias if i.fila in {_fila(AYU, 1), _fila(AYU, 2)}}
    assert (_fila(AYU, 3), "valor_ilegible", "marcar") in reglas
    assert por_fila[_fila(AYU, 3)]["votos"]["PT"] == 0
    assert (_fila(AYU, 4), "suma_fuera_tolerancia", "marcar") in reglas
    anticipado = por_fila[_fila(AYU, 5)]
    assert (anticipado["seccion"], anticipado["lista_nominal"], anticipado["total_votos"]) == (None, None, 1)
    assert (_fila(AYU, 6), "valor_fuera_catalogo", "detener") in reglas
    assert (_fila(AYU, 7), "valor_imposible", "detener") in reglas
    assert (_fila(AYU, 8), "valor_fuera_catalogo", "detener") in reglas
    assert (_fila(AYU, 9), "registro_duplicado", "detener") in reglas
    assert (_fila(AYU, 10), "registro_duplicado", "detener") in reglas
    assert por_fila[_fila(AYU, 12)]["seccion"] == 195
    assert por_fila[_fila(AYU, 12)]["tipo_casilla"] == "Extraordinaria 1 Contigua 2"

    sin_total = [i for i in lote.incidencias if i.fila == _fila(DIP, 1)]
    assert [(i.regla, i.columna, i.detalle) for i in sin_total] == [
        ("valor_imposible", "VTOTAL", "El acta no trae total")
    ]
    assert por_fila[_fila(DIP, 1)]["anulada"] is False
    assert por_fila[_fila(DIP, 2)]["principio"] == "rp"
    assert (_fila(DIP, 3), "valor_fuera_catalogo", "detener") in reglas
    assert (por_fila[_fila(DIP, 4)]["municipio_ieez"], por_fila[_fila(DIP, 4)]["distrito_local"]) == ("", 1)
    assert (_fila(DIP, 5), "valor_imposible", "detener") in reglas

    detenidas = {i.fila for i in lote.incidencias if i.accion.value == "detener"}
    assert detenidas == {
        _fila(AYU, 6),
        _fila(AYU, 7),
        _fila(AYU, 8),
        _fila(AYU, 9),
        _fila(AYU, 10),
        _fila(DIP, 1),
        _fila(DIP, 3),
        _fila(DIP, 5),
    }
    assert lote.filas_leidas == 17


def test_una_hoja_desconocida_detiene_el_archivo(tmp_path: Path) -> None:
    ruta = libro_2024(tmp_path / "c.xlsx")
    libro = openpyxl.load_workbook(ruta)
    libro.create_sheet("GUBERNATURA").append(["MUNICIPIO", "SECCIÓN", "CASILLA"])
    libro.save(ruta)
    (incidencia,) = ProcesadorComputos2024().leer(ruta).incidencias
    assert (incidencia.regla, incidencia.alcance.value) == ("formato_no_admitido", "archivo")
    assert "GUBERNATURA" in incidencia.detalle


@pytest.mark.parametrize(("hoja", "columna"), [(AYU, "VTOTAL"), (DIP, "DISTRITO")])
def test_una_columna_de_identificacion_faltante_detiene_el_archivo(
    tmp_path: Path, hoja: str, columna: str
) -> None:
    libro = openpyxl.Workbook()
    libro.active.title = hoja
    libro.active.append(["Título"])
    libro.active.append([c for c in _encabezados(HOJAS[hoja][0]) if c != columna])
    ruta = tmp_path / "c.xlsx"
    libro.save(ruta)
    lote = ProcesadorComputos2024().leer(ruta)
    assert {(i.regla, i.columna) for i in lote.incidencias} == {("columna_faltante", columna)}


@pytest.mark.django_db(transaction=True)
def test_de_la_entrada_a_plata(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    casillas: dict[str, list[dict[str, Any]]] = {
        AYU: [{"PAN": 3}, {"SECCIÓN": "* 1811"}, {"SECCIÓN": 101, "PAN": 4, "VTOTAL": 5}],
        DIP: [{"PAN": 1}, {"SECCIÓN": 1036, "CASILLA": "Contigua 2", "VTOTAL": None}],
    }
    fuente, nombre = CONJUNTO_IEEZ_2024
    ficha = {
        "fuente": fuente,
        "conjunto": nombre,
        "version": "resultados_computos_ayuntamiento_diputaciones_casilla_2024",
        "licencia": "Libre uso: Reglamento de Transparencia del IEEZ",
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-10-30",
    }
    registro = registrar_version(
        libro_2024(tmp_path / "resultados_computos_ayuntamiento_diputaciones_casilla_2024.xlsx", casillas),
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
    ) == (5, 4, 1)
    guardadas = list(ComputoCasillaIeez.objects.order_by("fila_origen"))
    assert [(c.cargo, c.proceso, c.anulada, c.total_votos) for c in guardadas] == [
        ("ayuntamiento", "2023-2024", False, 3),
        ("ayuntamiento", "2023-2024", True, None),
        ("ayuntamiento", "2023-2024", False, 5),
        ("diputacion", "2023-2024", False, 1),
    ]
    assert guardadas[3].distrito_local == 1
    marca = MarcaCalidad.objects.get()
    assert (marca.tabla, marca.fila_id, marca.columna, marca.tipo_id) == (
        "plata.ieez_computo_casilla",
        guardadas[2].pk,
        "VTOTAL",
        "suma_fuera_tolerancia",
    )
    assert Validacion.objects.filter(regla_id="valor_imposible").count() == 1
    assert OutboxOrm.objects.filter(evento="plata.conjunto_validado").count() == 1

    # Lo que territorial lee de esta plata para pasarla a oro (consultas de ingesta).
    lector = LectorTerritorioPlataOrm()
    assert lector.es_computos_ieez(registro.version_id)
    actas = lector.actas_ieez(registro.version_id)
    assert [(a.cargo, a.seccion, a.anulada, a.total_votos) for a in actas] == [
        ("ayuntamiento", 100, False, 3),
        ("ayuntamiento", 1811, True, None),
        ("ayuntamiento", 101, False, 5),
        ("diputacion", 100, False, 1),
    ]
    assert (actas[0].proceso, actas[0].hoja, actas[0].fila_hoja, actas[0].tipo_casilla) == (
        "2023-2024",
        AYU,
        4,
        "Básica",
    )
    assert actas[0].votos["PAN"] == 3
    assert actas[2].marcas == {"VTOTAL": ["suma_fuera_tolerancia"]}
    assert actas[0].marcas == {}
    assert actas[3].distrito_local == 1
