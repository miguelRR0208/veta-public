"""Integración: las bibliotecas de datos de E1 funcionan dentro de la imagen (ADR-022).

Comprueba lo que la tubería de bronce a oro necesita del entorno, no reglas de negocio:
proyectar entre EPSG:4326 y EPSG:6372 con PROJ, leer y escribir capas con pyogrio (con la
codificación que declara el `.cpg`), leer CSV en cp1252 sin perder ceros a la izquierda y validar
columnas con Pandera.
"""

from pathlib import Path

import pytest


def test_proj_conoce_la_proyeccion_de_inegi() -> None:
    from pyproj import CRS

    crs = CRS.from_epsg(6372)
    assert crs.is_projected
    assert crs.axis_info[0].unit_name == "metre"


def test_proj_ida_y_vuelta_entre_4326_y_6372() -> None:
    from pyproj import CRS, Transformer

    ida = Transformer.from_crs(4326, 6372, always_xy=True)
    vuelta = Transformer.from_crs(6372, 4326, always_xy=True)
    # Sobre el meridiano central de la proyección, x es exactamente el falso este que ella declara.
    operacion = CRS.from_epsg(6372).coordinate_operation
    assert operacion is not None
    parametros = {p.name: p.value for p in operacion.params}
    meridiano = parametros["Longitude of false origin"]
    falso_este = parametros["Easting at false origin"]
    x, y = ida.transform(meridiano, 23.0)
    assert x == pytest.approx(falso_este, abs=1e-6)
    lon, lat = vuelta.transform(x, y)
    assert lon == pytest.approx(meridiano, abs=1e-9)
    assert lat == pytest.approx(23.0, abs=1e-9)


def test_pyogrio_escribe_y_lee_un_shapefile_con_acentos(tmp_path: Path) -> None:
    import geopandas as gpd
    from shapely.geometry import box

    original = gpd.GeoDataFrame(
        {"CVEGEO": ["99001"], "NOMGEO": ["Benito Juárez"]},
        geometry=[box(2_500_000, 1_000_000, 2_501_000, 1_002_000)],
        crs="EPSG:6372",
    )
    ruta = tmp_path / "prueba.shp"
    original.to_file(ruta, engine="pyogrio", encoding="ISO-8859-1")

    leido = gpd.read_file(ruta, engine="pyogrio")

    assert leido.crs is not None and leido.crs.to_epsg() == 6372
    assert leido.loc[0, "CVEGEO"] == "99001"
    assert leido.loc[0, "NOMGEO"] == "Benito Juárez"
    assert leido.geometry.iloc[0].area == pytest.approx(original.geometry.iloc[0].area)


def test_pandas_lee_cp1252_y_conserva_las_claves_como_texto(tmp_path: Path) -> None:
    import pandas as pd

    ruta = tmp_path / "prueba.csv"
    ruta.write_bytes("CVE_MUN,NOM_MUN,ESTIMADOR\n001,Susticacán*,Error estándar\n".encode("cp1252"))

    tabla = pd.read_csv(ruta, encoding="cp1252", dtype=str, keep_default_na=False)

    assert tabla.loc[0, "CVE_MUN"] == "001"
    assert tabla.loc[0, "NOM_MUN"] == "Susticacán*"
    assert tabla.loc[0, "ESTIMADOR"] == "Error estándar"


def test_pandera_acepta_lo_valido_y_rechaza_lo_invalido() -> None:
    import pandas as pd
    import pandera.pandas as pa
    from pandera.errors import SchemaError

    esquema = pa.DataFrameSchema({"cvegeo": pa.Column(str, pa.Check.str_matches(r"^\d{5}$"))})

    esquema.validate(pd.DataFrame({"cvegeo": ["99001"]}))
    with pytest.raises(SchemaError):
        esquema.validate(pd.DataFrame({"cvegeo": ["9901"]}))


def test_pandas_lee_una_hoja_xlsx_con_openpyxl_sin_perder_ceros_ni_acentos(tmp_path: Path) -> None:
    """E3: los cómputos del IEEZ traen título arriba del encabezado y saltos de línea en él."""
    import pandas as pd
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    assert hoja is not None
    hoja.title = "AYUNTAMIENTOS"
    hoja.append(["CÓMPUTOS MUNICIPALES DE LA ELECCIÓN DE AYUNTAMIENTOS"])
    hoja.append(["MUNICIPIO", "SECCIÓN", "LISTA\nNOMINAL"])
    hoja.append(["NOCHISTLÁN DE MEJÍA", "0012", 537])
    libro.create_sheet("DIPUTACIONES")
    ruta = tmp_path / "computos.xlsx"
    libro.save(ruta)

    assert pd.ExcelFile(ruta, engine="openpyxl").sheet_names == ["AYUNTAMIENTOS", "DIPUTACIONES"]
    tabla = pd.read_excel(ruta, sheet_name="AYUNTAMIENTOS", header=1, dtype=str, engine="openpyxl")
    assert list(tabla.columns) == ["MUNICIPIO", "SECCIÓN", "LISTA\nNOMINAL"]
    assert tabla.iloc[0].tolist() == ["NOCHISTLÁN DE MEJÍA", "0012", "537"]
