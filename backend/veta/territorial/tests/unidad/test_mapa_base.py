"""Unidad: mapa base local (ADR-042). Caja envolvente, órdenes de las herramientas y rangos HTTP."""

import pytest

from veta.territorial.dominio import mapa_base as mb
from veta.territorial.dominio.rangos import RangoInvalido, rango_pedido

ZAC = mb.Caja(oeste=-104.42, sur=21.04, este=-100.74, norte=25.13)


# --- caja envolvente


def test_unir_cajas_y_poner_margen() -> None:
    otra = mb.Caja(-103.0, 20.0, -99.0, 24.0)
    assert mb.unir([ZAC, otra]) == mb.Caja(-104.42, 20.0, -99.0, 25.13)
    assert ZAC.con_margen(1.0) == mb.Caja(-105.42, 20.04, -99.74, 26.13)


def test_el_margen_no_sale_del_mundo_web_mercator() -> None:
    assert mb.Caja(-179.5, -84.0, 179.5, 84.0).con_margen(2) == mb.Caja(-180.0, -85.0511, 180.0, 85.0511)


def test_cajas_invalidas() -> None:
    with pytest.raises(ValueError, match="oeste"):
        mb.Caja(-100.0, 20.0, -101.0, 21.0)
    with pytest.raises(ValueError, match="sur"):
        mb.Caja(-101.0, 22.0, -100.0, 21.0)
    with pytest.raises(ValueError, match="ninguna"):
        mb.unir([])


def test_caja_como_texto_para_pmtiles() -> None:
    assert ZAC.como_texto() == "-104.420000,21.040000,-100.740000,25.130000"


# --- resolución de Web Mercator


def test_resolucion_por_zoom() -> None:
    assert mb.resolucion_mercator(0) == pytest.approx(156543.03392804097)
    assert mb.resolucion_mercator(12) == pytest.approx(38.21851414258813)
    with pytest.raises(ValueError, match="zoom"):
        mb.resolucion_mercator(-1)


def test_factores_de_vistas_generales() -> None:
    assert mb.factores_vistas(12, 9) == ["2", "4", "8"]
    assert mb.factores_vistas(9, 9) == []


# --- órdenes de las herramientas (listas de argumentos, sin shell)


def test_orden_de_recorte_vectorial() -> None:
    orden = mb.orden_extraer_vectorial(
        "https://build.protomaps.com/20261103.pmtiles", "/s/v.pmtiles", ZAC, 15
    )
    assert orden == [
        "pmtiles",
        "extract",
        "https://build.protomaps.com/20261103.pmtiles",
        "/s/v.pmtiles",
        "--bbox=-104.420000,21.040000,-100.740000,25.130000",
        "--maxzoom=15",
    ]


def test_ordenes_del_relieve() -> None:
    ordenes = mb.ordenes_relieve("/vsizip//e/cem.zip/z.tif", "/t", "/s/relieve.pmtiles", ZAC, zoom_maximo=12)
    programas = ["gdal_translate", "gdaldem", "gdalwarp", "gdal_translate", "gdaladdo", "pmtiles"]
    assert [o[0] for o in ordenes] == programas
    recorte, sombra, warp, mbtiles, vistas, convertir = ordenes
    # El CEM se recorta a la caja antes de sombrear (el nacional pesa 7 GB).
    assert recorte[-2:] == ["/vsizip//e/cem.zip/z.tif", "/t/cem_recorte.tif"] and "-projwin" in recorte
    assert "-multidirectional" in sombra and "111120" in sombra and sombra[-2] == "/t/cem_recorte.tif"
    assert warp[warp.index("-t_srs") + 1] == "EPSG:3857" and "-dstalpha" in warp
    assert "-cutline" not in warp
    assert warp[warp.index("-tr") + 1] == f"{mb.resolucion_mercator(12):.10f}"
    assert "TILE_FORMAT=WEBP" in mbtiles
    assert vistas[-7:] == ["2", "4", "8", "16", "32", "64", "128"]  # de z12 a z5
    assert convertir == ["pmtiles", "convert", "/t/relieve.mbtiles", "/s/relieve.pmtiles"]


def test_el_relieve_se_recorta_a_la_silueta() -> None:
    ordenes = mb.ordenes_relieve("/c.tif", "/t", "/s/r.pmtiles", ZAC, 12, silueta="/t/silueta.geojson")
    warp = ordenes[2]
    assert warp[warp.index("-cutline") + 1] == "/t/silueta.geojson"
    assert warp.index("-cutline") < warp.index("/t/relieve.tif")


def test_la_cobertura_del_pais_contiene_mexico() -> None:
    # Tijuana, Cancún, Tapachula y Matamoros (los extremos del país) quedan dentro.
    for x, y in [(-117.04, 32.53), (-86.85, 21.16), (-92.26, 14.9), (-97.5, 25.87)]:
        assert mb.CAJA_PAIS.oeste < x < mb.CAJA_PAIS.este and mb.CAJA_PAIS.sur < y < mb.CAJA_PAIS.norte
    assert mb.SATELITE_PAIS == ("/vsicurl/" + mb.SATELITE_NASA, "/vsicurl/" + mb.SATELITE_NASA_B1)


def test_ordenes_de_la_imagen_satelital() -> None:
    ordenes = mb.ordenes_satelite(
        "/vsicurl/https://x/A1_geo.tif", "/t", "/s/satelite.pmtiles", ZAC, zoom_maximo=9
    )
    recorte, _, mbtiles, vistas, convertir = ordenes
    # -projwin va de arriba a la izquierda a abajo a la derecha
    assert recorte[recorte.index("-projwin") + 1 : recorte.index("-projwin") + 5] == [
        "-104.420000",
        "25.130000",
        "-100.740000",
        "21.040000",
    ]
    assert "TILE_FORMAT=JPEG" in mbtiles
    assert vistas[-4:] == ["2", "4", "8", "16"]  # de z9 a z5
    assert convertir[-1] == "/s/satelite.pmtiles"


def test_zoom_fuera_de_rango() -> None:
    with pytest.raises(ValueError, match="zoom"):
        mb.orden_extraer_vectorial("u", "d", ZAC, 16)
    with pytest.raises(ValueError, match="zoom"):
        mb.ordenes_relieve("e", "/t", "d", ZAC, zoom_maximo=4)


def test_build_de_protomaps() -> None:
    assert mb.url_build("20261103") == "https://build.protomaps.com/20261103.pmtiles"
    with pytest.raises(ValueError, match="AAAAMMDD"):
        mb.url_build("2026-11-03")


def test_ultimo_build() -> None:
    # Entradas como las de `builds.json` de Protomaps, más una con nombre ajeno y otra sin nombre.
    builds: list[dict[str, object]] = [dict(key=f"{f}.pmtiles") for f in ("20261101", "20261103")]
    builds += [dict(key="x"), dict(otro=1)]
    assert mb.ultimo_build(builds) == "20261103"
    with pytest.raises(ValueError, match="build"):
        mb.ultimo_build([])


def test_los_recursos_dicen_fuente_licencia_y_credito() -> None:
    for capa in mb.CAPAS:
        recurso = mb.RECURSOS[capa]
        assert recurso.fuente and recurso.licencia and recurso.atribucion
    assert "OpenStreetMap" in mb.RECURSOS["vectorial"].atribucion
    assert "INEGI" in mb.RECURSOS["relieve"].atribucion
    assert "NASA Earth Observatory" in mb.RECURSOS["satelite"].atribucion


# --- el CEM como llega del INEGI


def test_rasters_del_cem_dentro_de_lo_descargado() -> None:
    nombres = [
        "leeme.txt",
        "Zacatecas_r15m.bil",
        "Zacatecas_r15m.hdr",
        "b/F13B58.TIF",
        "carpeta/",
        "x.tif.xml",
    ]
    assert mb.rasters_dem(nombres) == ["Zacatecas_r15m.bil", "b/F13B58.TIF"]


def test_ruta_gdal_y_mosaico() -> None:
    assert mb.ruta_gdal_en_zip("/datos/entrada/mapa_base/cem.zip", "z.bil") == (
        "/vsizip//datos/entrada/mapa_base/cem.zip/z.bil"
    )
    assert mb.orden_mosaico(["a.tif", "b.tif"], "/t/cem.vrt") == [
        "gdalbuildvrt",
        "/t/cem.vrt",
        "a.tif",
        "b.tif",
    ]
    with pytest.raises(ValueError, match="elevación"):
        mb.orden_mosaico([], "/t/cem.vrt")


# --- rangos HTTP (servir PMTiles por partes)


@pytest.mark.parametrize(
    ("cabecera", "esperado"),
    [
        (None, None),
        ("bytes=0-99", (0, 99)),
        ("bytes=100-", (100, 999)),
        ("bytes=-10", (990, 999)),
        ("bytes=990-5000", (990, 999)),
        ("bytes=-5000", (0, 999)),
    ],
)
def test_rangos_validos(cabecera: str | None, esperado: tuple[int, int] | None) -> None:
    assert rango_pedido(cabecera, 1000) == esperado


@pytest.mark.parametrize(
    "cabecera", ["bytes=1000-", "bytes=5-2", "bytes=-0", "bytes=a-b", "items=0-1", "bytes=0-1,5-6"]
)
def test_rangos_invalidos(cabecera: str) -> None:
    with pytest.raises(RangoInvalido):
        rango_pedido(cabecera, 1000)


def test_rango_de_archivo_vacio() -> None:
    with pytest.raises(RangoInvalido):
        rango_pedido("bytes=0-0", 0)
