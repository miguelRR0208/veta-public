"""Integración: procesador del ITER 2020 (I-004) con un paquete sintético que copia la estructura del
original (`iter_32_cpv2020/conjunto_de_datos/conjunto_de_datos_iter_32CSV20.csv`, UTF-8 con BOM).
Nombres, coordenadas y poblaciones inventados. El original se probó aparte.
"""

import csv
import io
import os
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.db import transaction

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.iter2020 import (
    CONJUNTO_ITER2020,
    TABLA,
    TABLA_TABULAR,
    ProcesadorIter2020,
)
from veta.ingesta.adaptadores.orm.plata_iter2020 import LocalidadIter2020
from veta.ingesta.adaptadores.orm.plata_tabular import DatoTabular
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import RUTA_CONJUNTOS, cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import registrar_version

ENCABEZADO = [
    "ENTIDAD",
    "NOM_ENT",
    "MUN",
    "NOM_MUN",
    "LOC",
    "NOM_LOC",
    "LONGITUD",
    "LATITUD",
    "ALTITUD",
    "POBTOT",
]
FILAS = [
    ["32", "Entidad", "000", "Total", "0000", "Total de la Entidad", "", "", "", "300"],
    ["32", "Entidad", "000", "Total", "9998", "Localidades de una vivienda", "", "", "", "3"],
    ["32", "Entidad", "001", "Municipio Uno", "0000", "Total del Municipio", "", "", "", "300"],
    [
        "32",
        "Entidad",
        "001",
        "Municipio Uno",
        "0001",
        "Localidad Ñandú",
        "103°05'28.284\" W",
        "21°28'15.157\" N",
        "1300",
        "250",
    ],
    [
        "32",
        "Entidad",
        "001",
        "Municipio Uno",
        "0002",
        "Ranchería Dos",
        "103°04'21.628\" W",
        "21°30'50.617\" N",
        "1400",
        "*",
    ],
    ["32", "Entidad", "001", "Municipio Uno", "9999", "Localidades de dos viviendas", "", "", "", "47"],
]
SIN_DIFERENCIA = Decimal("0.0000001")


def paquete_iter(destino: Path, filas: list[list[str]] = FILAS, encabezado: list[str] = ENCABEZADO) -> Path:
    texto = io.StringIO()
    escritor = csv.writer(texto, lineterminator="\n")
    escritor.writerow(encabezado)
    escritor.writerows(filas)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "iter_32_cpv2020/conjunto_de_datos/conjunto_de_datos_iter_32CSV20.csv", "﻿" + texto.getvalue()
        )
        z.writestr(
            "iter_32_cpv2020/diccionario_datos/diccionario_datos_iter_32CSV20.csv", "Num,Indicador\n1,x\n"
        )
    return destino


def test_el_nombre_del_conjunto_coincide_con_el_catalogo() -> None:
    with RUTA_CONJUNTOS.open(encoding="utf-8", newline="") as archivo:
        assert CONJUNTO_ITER2020 in {(f["fuente"], f["nombre"]) for f in csv.DictReader(archivo)}


def test_solo_entran_localidades_con_coordenadas_decimales_y_punto(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorIter2020().leer(paquete_iter(tmp_path / "iter.zip"))

    assert [(i.regla, i.marca) for i in lote.incidencias] == [("dato_reservado", "reservado")]
    assert [f.cvegeo for f in lote.filas if f.tabla == TABLA] == ["320010001", "320010002"]
    assert lote.filas_leidas == len(FILAS)
    primera = lote.filas[0].valores
    assert primera["nom_loc"] == "Localidad Ñandú"
    assert (
        abs(primera["longitud"] - (-(Decimal(103) + Decimal(5) / 60 + Decimal("28.284") / 3600)))
        < SIN_DIFERENCIA
    )
    assert primera["pobtot"] == 250
    assert primera["punto"] is not None


def test_tambien_sale_la_poblacion_urbana_y_rural_de_la_entidad_y_sus_municipios(
    tmp_path: Path, settings: Any
) -> None:
    # E13, sesión 4. Una localidad de 2,500 o más es urbana; la reservada y los agregados de una y dos
    # viviendas quedan en lo rural (total menos urbana).
    settings.VETA_ENTIDADES = ["32"]
    filas = [
        ["32", "Entidad", "000", "Total", "0000", "Total de la Entidad", "", "", "", "3300"],
        ["32", "Entidad", "001", "Municipio Uno", "0000", "Total del Municipio", "", "", "", "3300"],
        [*FILAS[3][:9], "3000"],
        *FILAS[4:],
    ]
    lote = ProcesadorIter2020().leer(paquete_iter(tmp_path / "iter.zip", filas))

    ambito = {f.cvegeo: f for f in lote.filas if f.tabla == TABLA_TABULAR}
    assert set(ambito) == {"32", "32001"}
    assert ambito["32"].fila_origen == 2 and ambito["32"].valores["dimensiones"] == {}
    assert ambito["32001"].valores["valores"] == {
        "pob_urbana": Decimal(3000),
        "pob_rural": Decimal(300),
        "pct_urbana": Decimal("90.91"),
        "pct_rural": Decimal("9.09"),
    }
    assert set(lote.originales) >= {2, 3}


def test_si_los_municipios_no_suman_el_total_las_localidades_entran_sin_urbana_y_rural(
    tmp_path: Path, settings: Any
) -> None:
    settings.VETA_ENTIDADES = ["32"]
    filas = [*FILAS[:2], [*FILAS[2][:9], "299"], *FILAS[3:]]
    lote = ProcesadorIter2020().leer(paquete_iter(tmp_path / "iter.zip", filas))

    assert [f.cvegeo for f in lote.filas] == ["320010001", "320010002"]
    (aviso,) = [i for i in lote.incidencias if i.regla == "suma_fuera_tolerancia"]
    assert aviso.accion.value == "marcar" and "no da el total" in aviso.detalle


ZIP_REAL = (
    Path(os.environ.get("VETA_DATOS_PUBLICOS", "/no-existe")) / "censo2020/original/iter_32_cpv2020_csv.zip"
)


@pytest.mark.skipif(not ZIP_REAL.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_urbana_y_rural_con_el_iter_real(settings: Any) -> None:
    # Cifras de control calculadas aparte del mismo archivo; el INEGI publica 63 % urbana y 37 % rural.
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorIter2020().leer(ZIP_REAL)

    ambito = {f.cvegeo: f.valores["valores"] for f in lote.filas if f.tabla == TABLA_TABULAR}
    assert len(ambito) == 59  # la entidad y sus 58 municipios
    assert ambito["32"] == {
        "pob_urbana": Decimal(1_026_099),
        "pob_rural": Decimal(596_039),
        "pct_urbana": Decimal("63.26"),
        "pct_rural": Decimal("36.74"),
    }
    assert ambito["32010"]["pct_urbana"] == Decimal("72.36")  # Fresnillo
    assert sum(1 for v in ambito.values() if v["pob_urbana"] == 0) == 15
    assert not [i for i in lote.incidencias if i.regla == "suma_fuera_tolerancia"]


def test_la_poblacion_reservada_queda_vacia_con_su_marca(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorIter2020().leer(paquete_iter(tmp_path / "iter.zip"))

    segunda = lote.filas[1]
    assert segunda.valores["pobtot"] is None
    (marca,) = [i for i in lote.incidencias if i.fila == segunda.fila_origen]
    assert (marca.accion.value, marca.marca, marca.columna) == ("marcar", "reservado", "POBTOT")


def test_coordenadas_ilegibles_o_fuera_de_mexico_detienen_su_registro(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    filas = [
        *FILAS[:4],
        [
            "32",
            "Entidad",
            "001",
            "Municipio Uno",
            "0003",
            "Coordenada rota",
            "103.09 W",
            "21°28'15\" N",
            "1",
            "5",
        ],
        [
            "32",
            "Entidad",
            "001",
            "Municipio Uno",
            "0004",
            "En el mar",
            "150°00'00\" W",
            "21°28'15\" N",
            "1",
            "5",
        ],
    ]
    lote = ProcesadorIter2020().leer(paquete_iter(tmp_path / "iter.zip", filas))

    detenidas = {(i.fila, i.regla) for i in lote.incidencias if i.accion.value == "detener"}
    assert {regla for _, regla in detenidas} == {"valor_ilegible", "valor_imposible"}
    assert len(detenidas) == 2


def test_una_localidad_repetida_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorIter2020().leer(paquete_iter(tmp_path / "iter.zip", [*FILAS, FILAS[3]]))
    assert "territorio_faltante_o_duplicado" in {i.regla for i in lote.incidencias}


def test_una_columna_faltante_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    sin_lat = [c for c in ENCABEZADO if c != "LATITUD"]
    filas = [[v for c, v in zip(ENCABEZADO, f, strict=True) if c != "LATITUD"] for f in FILAS]
    lote = ProcesadorIter2020().leer(paquete_iter(tmp_path / "iter.zip", filas, sin_lat))
    assert ("columna_faltante", "LATITUD") in {(i.regla, i.columna) for i in lote.incidencias}


def test_un_archivo_de_otra_entidad_se_detiene(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["14"]
    lote = ProcesadorIter2020().leer(paquete_iter(tmp_path / "iter.zip"))
    assert {i.regla for i in lote.incidencias} == {"territorio_faltante_o_duplicado"}
    assert lote.filas == []


@pytest.mark.django_db(transaction=True)
def test_de_la_entrada_a_plata(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    fuente, nombre = CONJUNTO_ITER2020
    registro = registrar_version(
        paquete_iter(tmp_path / "iter_32_cpv2020_csv.zip"),
        {
            "fuente": fuente,
            "conjunto": nombre,
            "version": "2020",
            "licencia": "Términos de libre uso de la información del INEGI",
            "mecanismo": "M-08",
            "fecha_obtencion": "2026-10-30",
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
    localidades = list(LocalidadIter2020.objects.order_by("cvegeo"))
    assert [loc.cvegeo for loc in localidades] == ["320010001", "320010002"]
    assert localidades[0].punto is not None and localidades[0].punto.srid == 6372
    assert localidades[1].pobtot is None
    # E13: la población urbana y rural de la entidad y del municipio, en la plata tabular.
    tabular = {(d.cvegeo, d.variable): d.valor for d in DatoTabular.objects.all()}
    assert len(tabular) == 8
    assert tabular[("32", "pob_rural")] == 300 and tabular[("32001", "pct_rural")] == Decimal("100.00")
