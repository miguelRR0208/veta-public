"""Integración: procesador de la Encuesta Intercensal 2025 (I-001 a I-091) con un paquete sintético que copia
la estructura del original (`conjunto_de_datos/conjunto_datos_eic2025_105.csv` en cp1252; cinco renglones
por territorio, uno por estimador). Nombres y cifras inventados. El original se probó aparte.
"""

import csv
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.db import transaction

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.eic2025 import CONJUNTO_EIC2025, ProcesadorEic2025
from veta.ingesta.adaptadores.orm.plata_eic2025 import TerritorioEic2025
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import RUTA_CONJUNTOS, cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import registrar_version

ID = ["CVEGEO", "CVE_ENT", "NOM_ENT", "CVE_MUN", "NOM_MUN", "CVE_LOC", "NOM_LOC", "ESTIMADOR"]
VARIABLES = ["POBTOT", "PCN_VPH_INTER", "MEDIANA_POBTOT"]
ESTIMADORES = [
    "Valor",
    "Error estándar",
    "Límite inferior de confianza",
    "Límite superior de confianza",
    "Coeficiente de variación",
]


def _territorio(
    cvegeo: str, ent: str, mun: str, loc: str, nombre: str, cifras: list[list[str]]
) -> list[list[str]]:
    return [
        [cvegeo, ent, "Entidad", mun, nombre, loc, "Localidad" if loc != "0000" else nombre, est, *valores]
        for est, valores in zip(ESTIMADORES, cifras, strict=True)
    ]


NORMAL = [
    ["1000", "75.7", "30"],
    ["10", "1.2", "NA"],
    ["980", "73.3", "NA"],
    ["1020", "78.1", "NA"],
    ["1", "1.6", "NA"],
]
IMPRECISO = [
    ["200", "40.5", "28"],
    ["30", "13", "NA"],
    ["150", "19", "NA"],
    ["250", "62", "NA"],
    ["15", "32.1", "NA"],
]
CENSADO = [["50", "20", "35"], ["0", "0", "NA"], ["50", "20", "NA"], ["50", "20", "NA"], ["0", "0", "NA"]]


def filas_sinteticas() -> list[list[str]]:
    return [
        *_territorio("320000000", "32", "000", "0000", "Total de la entidad", NORMAL),
        *_territorio("320010000", "32", "001", "0000", "Municipio Uno", IMPRECISO),
        *_territorio("320020000", "32", "002", "0000", "Municipio Dos*", CENSADO),
        *_territorio("320010001", "32", "001", "0001", "Municipio Uno", NORMAL),
        *_territorio("320019997", "32", "001", "9997", "Municipio Uno", NORMAL),
        *_territorio("140000000", "14", "000", "0000", "Total de otra entidad", NORMAL),
    ]


def paquete_eic(
    destino: Path, filas: list[list[str]] | None = None, encabezado: list[str] | None = None
) -> Path:
    texto = io.StringIO()
    escritor = csv.writer(texto, lineterminator="\r\n")
    escritor.writerow(encabezado or [*ID, *VARIABLES])
    escritor.writerows(filas if filas is not None else filas_sinteticas())
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("conjunto_de_datos/conjunto_datos_eic2025_105.csv", texto.getvalue().encode("cp1252"))
        z.writestr("diccionario_datos/diccionario_datos_eic2025_105.csv", "Núm,Indicador\n1,x\n".encode())
    return destino


def _leer(tmp_path: Path, **opciones: Any) -> Any:
    return ProcesadorEic2025().leer(paquete_eic(tmp_path / "eic.zip", **opciones))


def test_el_nombre_del_conjunto_coincide_con_el_catalogo() -> None:
    with RUTA_CONJUNTOS.open(encoding="utf-8", newline="") as archivo:
        assert CONJUNTO_EIC2025 in {(f["fuente"], f["nombre"]) for f in csv.DictReader(archivo)}


def test_solo_entidad_y_municipios_de_las_entidades_configuradas(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = _leer(tmp_path)

    assert [(f.cvegeo, f.valores["nivel"]) for f in lote.filas] == [
        ("32", "entidad"),
        ("32001", "municipio"),
        ("32002", "municipio"),
    ]
    assert lote.filas_leidas == len(filas_sinteticas())
    assert lote.filas[0].fila_origen == 2  # renglón «Valor» del original (el 1 es el encabezado)


def test_los_cinco_estimadores_se_guardan_como_texto_exacto(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    entidad = _leer(tmp_path).filas[0].valores["valores"]

    assert entidad["PCN_VPH_INTER"] == {
        "valor": "75.7",
        "error_estandar": "1.2",
        "limite_inferior": "73.3",
        "limite_superior": "78.1",
        "cv": "1.6",
    }
    assert entidad["MEDIANA_POBTOT"] == {
        "valor": "30",
        "error_estandar": None,
        "limite_inferior": None,
        "limite_superior": None,
        "cv": None,
    }


def test_censado_completo_se_reconoce_y_se_limpia_el_nombre(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    censado = _leer(tmp_path).filas[2].valores
    assert (censado["nombre"], censado["censo_completo"], censado["muestra_insuficiente"]) == (
        "Municipio Dos",
        True,
        False,
    )


def test_precision_baja_pasa_con_marca_en_su_variable(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = _leer(tmp_path)
    marcas = [(i.fila, i.columna, i.marca, i.accion.value) for i in lote.incidencias]
    assert marcas == [(lote.filas[1].fila_origen, "PCN_VPH_INTER", "precision_baja", "marcar")]


def test_un_porcentaje_imposible_detiene_su_territorio(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    malo = [fila[:] for fila in filas_sinteticas()]
    malo[5][9] = "130"  # «Valor» de PCN_VPH_INTER del Municipio Uno
    lote = _leer(tmp_path, filas=malo)
    detenidas = [(i.regla, i.columna) for i in lote.incidencias if i.accion.value == "detener"]
    assert detenidas == [("valor_imposible", "PCN_VPH_INTER")]


def test_un_estimador_repetido_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    filas = filas_sinteticas()
    lote = _leer(tmp_path, filas=[*filas, filas[0]])
    assert "territorio_faltante_o_duplicado" in {i.regla for i in lote.incidencias}


def test_un_territorio_sin_renglon_de_valor_se_detiene(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    filas = [f for f in filas_sinteticas() if not (f[0] == "320020000" and f[7] == "Valor")]
    lote = _leer(tmp_path, filas=filas)
    assert [f.cvegeo for f in lote.filas] == ["32", "32001"]
    assert ("valor_imposible", "ESTIMADOR") in {(i.regla, i.columna) for i in lote.incidencias}


def test_una_columna_de_identificacion_faltante_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    encabezado = [c for c in [*ID, *VARIABLES] if c != "ESTIMADOR"]
    filas = [f[:7] + f[8:] for f in filas_sinteticas()]
    lote = _leer(tmp_path, filas=filas, encabezado=encabezado)
    assert ("columna_faltante", "ESTIMADOR") in {(i.regla, i.columna) for i in lote.incidencias}


@pytest.mark.django_db(transaction=True)
def test_de_la_entrada_a_plata(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    fuente, nombre = CONJUNTO_EIC2025
    registro = registrar_version(
        paquete_eic(tmp_path / "conjunto_de_datos_eic2025_105_csv.zip"),
        {
            "fuente": fuente,
            "conjunto": nombre,
            "version": "2025",
            "licencia": "Términos de libre uso de la información del INEGI",
            "mecanismo": "M-08",
            "fecha_obtencion": "2026-10-30",
            "fecha_corte": "2025-10-15",
        },
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(tmp_path / "bronce"),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert registro.version_id is not None, registro.incidencias

    resultado = procesar(registro.version_id)

    assert resultado.estado == "completa", resultado
    assert sorted(TerritorioEic2025.objects.values_list("cvegeo", flat=True)) == ["32", "32001", "32002"]
    MarcaCalidad = apps.get_model("ingesta", "MarcaCalidad")
    (marca,) = MarcaCalidad.objects.all()
    assert (marca.tabla, marca.columna, marca.tipo_id) == (
        "plata.inegi_eic2025_territorio",
        "PCN_VPH_INTER",
        "precision_baja",
    )
    assert marca.fila_id == TerritorioEic2025.objects.get(cvegeo="32001").pk
