"""Integración: mapa base con GDAL, Tippecanoe y pmtiles reales de la imagen, sobre datos sintéticos chicos.

Sin red: el «build» de Protomaps es un PMTiles hecho aquí con Tippecanoe, el CEM es un GeoTIFF sintético y la
«imagen satelital» otro. Lo que se prueba es que las órdenes del dominio corren en esta imagen y producen
PMTiles válidos; la descarga real se corre a mano (necesita internet).
"""

import io
import json
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command

from veta.territorial.adaptadores.mapa_base import herramientas as h
from veta.territorial.adaptadores.orm.mapa_base import caja_de_entidades, silueta_de_entidades
from veta.territorial.aplicacion.preparar_mapa_base import OpcionesMapaBase, preparar_mapa_base
from veta.territorial.dominio import mapa_base as mb
from veta.territorial.management.commands.preparar_mapa_base import buscar_cem, fuentes_del_cem
from veta.territorial.tests.integracion.datos_sinteticos import sembrar_lectura

CAJA = mb.Caja(-103.2, 21.8, -101.8, 23.2)


def _correr(*orden: str) -> str:
    return subprocess.run(list(orden), check=True, capture_output=True, text=True).stdout  # noqa: S603


def _es_pmtiles(ruta: Path) -> None:
    assert ruta.read_bytes()[:7] == b"PMTiles"
    assert "tile type" in _correr("pmtiles", "show", str(ruta)).lower()


@pytest.fixture
def datos(tmp_path: Path) -> dict[str, Path]:
    origen = tmp_path / "origen"
    origen.mkdir()
    dem, rgb = origen / "dem.tif", origen / "rgb.tif"
    comunes = [
        "-of",
        "GTiff",
        "-outsize",
        "120",
        "120",
        "-a_srs",
        "EPSG:4326",
        "-a_ullr",
        "-103",
        "23",
        "-102",
        "22",
    ]
    _correr("gdal_create", *comunes, "-bands", "1", "-ot", "Int16", "-burn", "1500", str(dem))
    _correr(
        "gdal_create",
        *comunes,
        "-bands",
        "3",
        "-ot",
        "Byte",
        "-burn",
        "40",
        "-burn",
        "90",
        "-burn",
        "140",
        str(rgb),
    )
    geojson = origen / "lineas.geojson"
    geojson.write_text(
        json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
                    "geometry": {"type": "LineString", "coordinates": [[-104, 21], [-101, 24]]}}]}),
        encoding="utf-8",
    )  # fmt: skip
    build = origen / "build.pmtiles"
    _correr("tippecanoe", "-q", "-z", "8", "-o", str(build), "-l", "roads", str(geojson))
    silueta = origen / "silueta.geojson"
    silueta.write_text(
        json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
                    "geometry": {"type": "Polygon", "coordinates": [[[-102.9, 22.1], [-102.1, 22.1],
                                                                     [-102.5, 22.9], [-102.9, 22.1]]]}}]}),
        encoding="utf-8",
    )  # fmt: skip
    return {"dem": dem, "rgb": rgb, "build": build, "silueta": silueta}


def test_las_capas_raster_y_el_recorte_vectorial_con_las_herramientas_reales(
    tmp_path: Path, datos: dict[str, Path]
) -> None:
    herramientas = h.HerramientasSistema()
    salida = tmp_path / "base"
    opciones = OpcionesMapaBase(
        capas=("relieve", "satelite"), dem=str(datos["dem"]), satelite=(str(datos["rgb"]),), margen=0.0,
        zoom_relieve=7, zoom_satelite=6, cobertura=None, silueta=str(datos["silueta"]),
    )  # fmt: skip
    manifiesto = preparar_mapa_base(CAJA, salida, opciones, herramientas, datetime(2026, 11, 3, tzinfo=UTC))
    _es_pmtiles(salida / "relieve.pmtiles")
    _es_pmtiles(salida / "satelite.pmtiles")
    assert manifiesto["capas"]["relieve"]["bytes"] == (salida / "relieve.pmtiles").stat().st_size
    # El recorte vectorial con la misma orden que usa el build real de Protomaps.
    destino = tmp_path / "vectorial.pmtiles"
    herramientas.ejecutar(mb.orden_extraer_vectorial(str(datos["build"]), str(destino), CAJA, 6))
    _es_pmtiles(destino)


def test_un_programa_fuera_de_la_lista_no_corre() -> None:
    with pytest.raises(ValueError, match="no permitido"):
        h.HerramientasSistema().ejecutar(["bash", "-c", "echo"])


def test_una_orden_fallida_avisa_con_su_error(tmp_path: Path) -> None:
    with pytest.raises(h.OrdenFallida, match="gdaldem"):
        h.HerramientasSistema().ejecutar(
            ["gdaldem", "hillshade", str(tmp_path / "no.tif"), str(tmp_path / "s.tif")]
        )


def test_solo_se_descarga_por_https(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="HTTPS"):
        h.HerramientasSistema().descargar("http://ejemplo.org/a", tmp_path / "a")


def test_una_descarga_con_huella_distinta_no_queda(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Respuesta(io.BytesIO):
        def __enter__(self) -> "Respuesta":
            return self

    monkeypatch.setattr(h.urllib.request, "urlopen", lambda *a, **k: Respuesta(b"contenido"))
    with pytest.raises(h.OrdenFallida, match="huella"):
        h.HerramientasSistema().descargar("https://ejemplo.org/a", tmp_path / "a", sha256="0" * 64)
    assert list(tmp_path.iterdir()) == []
    h.HerramientasSistema().descargar("https://ejemplo.org/a", tmp_path / "a")
    assert (tmp_path / "a").read_bytes() == b"contenido"


# --- caja de las entidades y comando


@pytest.mark.django_db(transaction=True)
def test_caja_de_las_entidades(catalogos: None) -> None:
    assert caja_de_entidades(["32"]) is None  # sembradas sin geometría
    sembrar_lectura()
    caja = caja_de_entidades(["32"])
    assert caja is not None and -118 < caja.oeste < caja.este < -86 and 14 < caja.sur < caja.norte < 33
    assert silueta_de_entidades(["01"]) is None
    silueta = json.loads(silueta_de_entidades(["32"]) or "{}")
    assert silueta["features"][0]["geometry"]["type"] in {"Polygon", "MultiPolygon"}


@pytest.mark.django_db(transaction=True)
def test_el_comando_explica_lo_que_falta(catalogos: None, tmp_path: Path, settings: Any) -> None:
    settings.VETA_ENTRADA_DIR = tmp_path
    settings.VETA_TILES_DIR = tmp_path / "tiles"
    with pytest.raises(CommandError, match="Marco"):
        call_command("preparar_mapa_base", capas="relieve")
    sembrar_lectura()
    with pytest.raises(CommandError, match="CEM"):
        call_command("preparar_mapa_base", capas="relieve")


def test_el_cem_dentro_de_un_zip(tmp_path: Path) -> None:
    zip_ = tmp_path / "cem.zip"
    with zipfile.ZipFile(zip_, "w") as archivo:
        for nombre in ("F13B58.tif", "F13B68.tif", "leeme.txt"):
            archivo.writestr(nombre, b"x")
    assert fuentes_del_cem(zip_) == [f"/vsizip/{zip_}/F13B58.tif", f"/vsizip/{zip_}/F13B68.tif"]
    assert buscar_cem(tmp_path) == zip_
    (tmp_path / "otro.zip").write_bytes(b"")
    with pytest.raises(CommandError, match="deja solo"):
        buscar_cem(tmp_path)
