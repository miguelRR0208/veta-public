"""Integración: procesador de la capa de secciones del marco electoral del INE (`mgs_32`) con un ZIP sintético
que copia la estructura del original: carpeta `mgs_32/` con `SECCION.shp` en UTM 13 norte (EPSG:32613) y otra
capa al lado con nombres. Geometrías y números inventados.

El original (1,793 secciones de la 32) se revisó aparte el 4 nov 2026: EPSG:32613, columnas enteras y ninguna
geometría inválida.
"""

import csv
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import geopandas as gpd
import pytest
from django.apps import apps
from django.db import transaction
from pyproj import Transformer
from shapely.geometry import Polygon, box

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.mgs_ine import CONJUNTO_MGS_SECCION, ProcesadorSeccionesIne
from veta.ingesta.adaptadores.orm.plata_ine import SeccionIne
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import RUTA_CONJUNTOS, cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import registrar_version

OutboxOrm = apps.get_model("plataforma", "OutboxOrm")
COLUMNAS = ("entidad", "distrito_f", "distrito_l", "municipio", "seccion", "tipo")
SECCIONES = [
    (32, 1, 18, 9, 114, 3),
    (32, 1, 18, 9, 115, 4),
    (32, 2, 1, 56, 1791, 2),
    (14, 1, 1, 1, 10, 2),
]


def _cuadro(i: int) -> Polygon:
    return box(700_000 + i * 1000, 2_500_000, 700_900 + i * 1000, 2_500_900)


def zip_sintetico(
    destino: Path,
    *,
    filas: Sequence[tuple[int, ...]] = SECCIONES,
    crs: str | None = "EPSG:32613",
    invalida: bool = False,
    sin_seccion: bool = False,
    sin_columna: str | None = None,
) -> Path:
    capas = destino.parent / "mgs_32"
    capas.mkdir(exist_ok=True)
    if not sin_seccion:
        geometrias = [_cuadro(i) for i in range(len(filas))]
        if invalida:  # un moño: se cruza consigo mismo
            geometrias[0] = Polygon(
                [(700_000, 2_500_000), (701_000, 2_501_000), (701_000, 2_500_000), (700_000, 2_501_000)]
            )
        atributos = [dict(zip(COLUMNAS, f, strict=True)) for f in filas]
        if sin_columna:
            for fila in atributos:
                fila.pop(sin_columna)
        gpd.GeoDataFrame(atributos, geometry=geometrias, crs=crs).to_file(
            capas / "SECCION.shp", engine="pyogrio"
        )
    gpd.GeoDataFrame(
        [{"entidad": 32, "municipio": 9, "nombre": "Municipio Ñandú"}],
        geometry=[_cuadro(0)],
        crs="EPSG:32613",
    ).to_file(capas / "MUNICIPIO.shp", engine="pyogrio")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for archivo in sorted(capas.iterdir()):
            z.write(archivo, f"mgs_32/{archivo.name}")
    return destino


def test_el_nombre_del_conjunto_coincide_con_el_catalogo() -> None:
    with RUTA_CONJUNTOS.open(encoding="utf-8", newline="") as archivo:
        nombres = {(f["fuente"], f["nombre"]) for f in csv.DictReader(archivo)}
    assert CONJUNTO_MGS_SECCION in nombres


def test_leer_recorta_a_las_entidades_y_reproyecta_a_6372(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorSeccionesIne().leer(zip_sintetico(tmp_path / "mgs.zip"))

    assert lote.incidencias == []
    assert lote.filas_leidas == 3
    assert [(f.cvegeo, f.valores["seccion"]) for f in lote.filas] == [
        ("32009", 114),
        ("32009", 115),
        ("32056", 1791),
    ]
    primera = lote.filas[0].valores
    assert (primera["cve_ent"], primera["cve_mun"]) == ("32", "009")
    assert (primera["distrito_federal"], primera["distrito_local"], primera["tipo_ine"]) == (1, 18, "3")
    ida = Transformer.from_crs(32613, 6372, always_xy=True)
    esquinas = [ida.transform(x, y) for x in (700_000, 700_900) for y in (2_500_000, 2_500_900)]
    esperado = (min(x for x, _ in esquinas), min(y for _, y in esquinas))
    minx, miny, _, _ = primera["geom"].bounds
    assert (minx, miny) == pytest.approx(esperado, abs=1.0)
    assert primera["geom"].geom_type == "MultiPolygon"


def test_sin_proyeccion_declarada_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorSeccionesIne().leer(zip_sintetico(tmp_path / "mgs.zip", crs=None))
    assert {i.regla for i in lote.incidencias} == {"proyeccion_inesperada"}
    assert lote.filas == []


def test_un_zip_sin_la_capa_de_secciones_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorSeccionesIne().leer(zip_sintetico(tmp_path / "mgs.zip", sin_seccion=True))
    (incidencia,) = lote.incidencias
    assert (incidencia.regla, incidencia.alcance.value) == ("formato_no_admitido", "archivo")


def test_una_columna_faltante_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorSeccionesIne().leer(zip_sintetico(tmp_path / "mgs.zip", sin_columna="distrito_l"))
    assert ("columna_faltante", "distrito_l") in {(i.regla, i.columna) for i in lote.incidencias}


def test_una_seccion_repetida_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    filas = [*SECCIONES[:3], (32, 1, 18, 9, 114, 3)]
    lote = ProcesadorSeccionesIne().leer(zip_sintetico(tmp_path / "mgs.zip", filas=filas))
    (incidencia,) = lote.incidencias
    assert (incidencia.regla, incidencia.alcance.value) == ("territorio_faltante_o_duplicado", "archivo")
    assert "32-114" in incidencia.detalle


def test_un_numero_imposible_detiene_su_registro(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    filas = [*SECCIONES[:2], (32, 2, 1, 56, 0, 2)]
    lote = ProcesadorSeccionesIne().leer(zip_sintetico(tmp_path / "mgs.zip", filas=filas))
    (incidencia,) = lote.incidencias
    assert (incidencia.regla, incidencia.alcance.value, incidencia.columna) == (
        "valor_imposible",
        "registro",
        "seccion",
    )
    assert [f.valores["seccion"] for f in lote.filas] == [114, 115]


def test_una_geometria_invalida_detiene_solo_su_registro(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorSeccionesIne().leer(zip_sintetico(tmp_path / "mgs.zip", invalida=True))
    (incidencia,) = lote.incidencias
    assert (incidencia.regla, incidencia.alcance.value, incidencia.fila) == ("valor_imposible", "registro", 1)
    assert [f.valores["seccion"] for f in lote.filas] == [115, 1791]
    assert 1 in lote.originales


@pytest.mark.django_db(transaction=True)
def test_de_la_entrada_a_plata(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    fuente, nombre = CONJUNTO_MGS_SECCION
    ficha = {
        "fuente": fuente,
        "conjunto": nombre,
        "version": "mgs_32",
        "licencia": "Libre uso: términos y condiciones del INE",
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-10-31",
    }
    registro = registrar_version(
        zip_sintetico(tmp_path / "mgs_32.zip"),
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
    secciones = list(SeccionIne.objects.order_by("seccion"))
    assert [(s.cvegeo, s.seccion, s.distrito_local) for s in secciones] == [
        ("32009", 114, 18),
        ("32009", 115, 18),
        ("32056", 1791, 1),
    ]
    assert (secciones[0].geom.srid, secciones[0].geom.geom_type) == (6372, "MultiPolygon")
    assert OutboxOrm.objects.filter(evento="plata.conjunto_validado").count() == 1
