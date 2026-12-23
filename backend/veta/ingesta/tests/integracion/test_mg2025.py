"""Integración: procesador del Marco Geoestadístico 2025 (I-005) con un paquete sintético que copia la
estructura del original: un ZIP con `mg_2025_integrado.zip` adentro y las capas `conjunto_de_datos/00ent`,
`00mun` y `00l` en la proyección del INEGI y en ISO-8859-1. Geometrías y nombres inventados.

El original pesa 2.7 GB y no entra a las pruebas; se probó aparte (1 entidad y 58 municipios de la 32).
Las localidades de la capa `00l` son las del ITER sintético (320010001 y 320010002), para que el flujo
Marco → ITER deje el ámbito llenable al reprocesar.
"""

import csv
import io
import zipfile
from pathlib import Path
from typing import Any

import geopandas as gpd
import pytest
from django.apps import apps
from django.conf import settings as ajustes
from django.db import transaction
from shapely.geometry import box

from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.mg2025 import CONJUNTO_MG2025, ProcesadorMarcoGeoestadistico
from veta.ingesta.adaptadores.orm.bronce import Version
from veta.ingesta.adaptadores.orm.plata_mg2025 import EntidadMg2025, MunicipioMg2025
from veta.ingesta.adaptadores.orm.plata_tabular import DatoTabular
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.semillas import RUTA_CONJUNTOS, cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.tests.unidad.test_proyeccion_y_pandera import WKT_INEGI_INTEGRADO

OutboxOrm = apps.get_model("plataforma", "OutboxOrm")
ENTIDADES = [("32", "Entidad Sintética Uno"), ("14", "Entidad Sintética Dos")]
MUNICIPIOS = [
    ("32001", "32", "001", "Municipio Ñandú"),
    ("32002", "32", "002", "Municipio Dos"),
    ("32003", "32", "003", "Municipio Tres"),
    ("14001", "14", "001", "Municipio de Otra Entidad"),
]
# (CVEGEO de 9 dígitos, CVE_ENT, CVE_MUN, CVE_LOC, NOMGEO, AMBITO del INEGI). La de la 14 se
# recorta como el municipio 14001: el filtro por entidad vale también para la capa 00l.
LOCALIDADES = [
    ("320010001", "32", "001", "0001", "Localidad Ñandú", "Urbano"),
    ("320010002", "32", "001", "0002", "Ranchería Dos", "Rural"),
    ("140010001", "14", "001", "0001", "Localidad de Otra Entidad", "Urbano"),
]


def _capa(directorio: Path, nombre: str, atributos: list[dict[str, str]], crs: str) -> None:
    geometrias = [
        box(2_500_000 + i * 1000, 1_000_000, 2_500_900 + i * 1000, 1_000_900) for i in range(len(atributos))
    ]
    gpd.GeoDataFrame(atributos, geometry=geometrias, crs=crs).to_file(
        directorio / f"{nombre}.shp", engine="pyogrio", encoding="ISO-8859-1"
    )


def paquete_sintetico(
    destino: Path,
    *,
    municipios: list[tuple[str, str, str, str]] = MUNICIPIOS,
    localidades: list[tuple[str, str, str, str, str, str]] = LOCALIDADES,
    crs: str = WKT_INEGI_INTEGRADO,
    sin_columna: str | None = None,
) -> Path:
    capas = destino.parent / "capas"
    capas.mkdir(exist_ok=True)
    _capa(capas, "00ent", [{"CVEGEO": c, "CVE_ENT": c, "NOMGEO": n} for c, n in ENTIDADES], crs)
    filas = [{"CVEGEO": g, "CVE_ENT": e, "CVE_MUN": m, "NOMGEO": n} for g, e, m, n in municipios]
    if sin_columna:
        for fila in filas:
            fila.pop(sin_columna)
    _capa(capas, "00mun", filas, crs)
    filas_00l = [
        {"CVEGEO": g, "CVE_ENT": e, "CVE_MUN": m, "CVE_LOC": loc, "NOMGEO": n, "AMBITO": a}
        for g, e, m, loc, n, a in localidades
    ]
    _capa(capas, "00l", filas_00l, crs)
    interno = io.BytesIO()
    with zipfile.ZipFile(interno, "w", zipfile.ZIP_DEFLATED) as z:
        for archivo in sorted(capas.iterdir()):
            z.write(archivo, f"conjunto_de_datos/{archivo.name}")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mg_2025_integrado.zip", interno.getvalue())
        z.writestr("leeme.txt", "paquete sintético de prueba")
    return destino


def test_el_nombre_del_conjunto_coincide_con_el_catalogo() -> None:
    with RUTA_CONJUNTOS.open(encoding="utf-8", newline="") as archivo:
        nombres = {(f["fuente"], f["nombre"]) for f in csv.DictReader(archivo)}
    assert CONJUNTO_MG2025 in nombres


def test_leer_recorta_a_las_entidades_configuradas_y_conserva_acentos(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorMarcoGeoestadistico().leer(paquete_sintetico(tmp_path / "mg.zip"))

    assert lote.incidencias == []
    por_tabla: dict[str, list[Any]] = {}
    for fila in lote.filas:
        por_tabla.setdefault(fila.tabla or "", []).append(fila)
    assert [f.cvegeo for f in por_tabla["plata.inegi_mg2025_entidad"]] == ["32"]
    assert [f.cvegeo for f in por_tabla["plata.inegi_mg2025_municipio"]] == ["32001", "32002", "32003"]
    assert por_tabla["plata.inegi_mg2025_municipio"][0].valores["nomgeo"] == "Municipio Ñandú"
    # La capa 00l: solo el ámbito urbano/rural, sin geometría a plata (la de la 14 se recorta).
    assert [f.cvegeo for f in por_tabla["plata.dato_tabular"]] == ["320010001", "320010002"]
    assert [f.valores["valores"]["ambito"] for f in por_tabla["plata.dato_tabular"]] == [
        "urbana",
        "rural",
    ]
    assert lote.filas_leidas == 6
    assert len({f.fila_origen for f in lote.filas}) == 6


def test_una_proyeccion_distinta_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorMarcoGeoestadistico().leer(paquete_sintetico(tmp_path / "mg.zip", crs="EPSG:4326"))
    assert {i.regla for i in lote.incidencias} == {"proyeccion_inesperada"}


def test_una_columna_faltante_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    lote = ProcesadorMarcoGeoestadistico().leer(paquete_sintetico(tmp_path / "mg.zip", sin_columna="NOMGEO"))
    assert ("columna_faltante", "NOMGEO") in {(i.regla, i.columna) for i in lote.incidencias}


def test_una_clave_incongruente_detiene_su_registro(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    municipios = [*MUNICIPIOS[:2], ("32099", "32", "003", "Clave que no cuadra")]
    lote = ProcesadorMarcoGeoestadistico().leer(paquete_sintetico(tmp_path / "mg.zip", municipios=municipios))
    (incidencia,) = lote.incidencias
    assert (incidencia.regla, incidencia.alcance.value, incidencia.columna) == (
        "valor_imposible",
        "registro",
        "CVEGEO",
    )


def test_un_municipio_duplicado_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    municipios = [*MUNICIPIOS[:2], MUNICIPIOS[1]]
    lote = ProcesadorMarcoGeoestadistico().leer(paquete_sintetico(tmp_path / "mg.zip", municipios=municipios))
    assert {i.regla for i in lote.incidencias} == {"territorio_faltante_o_duplicado"}


def test_una_entidad_configurada_que_no_viene_detiene_el_archivo(tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32", "99"]
    lote = ProcesadorMarcoGeoestadistico().leer(paquete_sintetico(tmp_path / "mg.zip"))
    (incidencia,) = lote.incidencias
    assert incidencia.regla == "territorio_faltante_o_duplicado"
    assert "99" in incidencia.detalle


@pytest.mark.django_db(transaction=True)
def test_de_la_entrada_a_plata(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    cargar_fuentes_y_conjuntos()
    fuente, nombre = CONJUNTO_MG2025
    ficha = {
        "fuente": fuente,
        "conjunto": nombre,
        "version": "2025",
        "licencia": "Términos de libre uso de la información del INEGI",
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-10-31",
        "fecha_corte": "2025-07-31",
    }
    registro = registrar_version(
        paquete_sintetico(tmp_path / "794551163061_s.zip"),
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
    assert Version.objects.get(pk=registro.version_id).estado_id == "procesada"
    (entidad,) = EntidadMg2025.objects.all()
    assert (entidad.cvegeo, entidad.geom.srid, entidad.geom.geom_type) == ("32", 6372, "MultiPolygon")
    assert sorted(MunicipioMg2025.objects.values_list("cvegeo", flat=True)) == ["32001", "32002", "32003"]
    assert MunicipioMg2025.objects.get(cvegeo="32001").nomgeo == "Municipio Ñandú"
    assert sorted(DatoTabular.objects.values_list("cvegeo", "texto")) == [
        ("320010001", "urbana"),
        ("320010002", "rural"),
    ]
    assert OutboxOrm.objects.filter(evento="plata.conjunto_validado").count() == 1
    assert ajustes.VETA_ENTIDADES == ["32"]
