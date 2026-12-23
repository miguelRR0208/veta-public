"""Unidad: comprobación de la proyección del INEGI y traducción de fallas de Pandera a reglas RT-18."""

import pandas as pd
import pandera.pandas as pa
import pytest

from veta.ingesta.adaptadores.conjuntos.pandera_rt18 import incidencias_de_pandera
from veta.ingesta.adaptadores.conjuntos.proyeccion import coincide_con_6372
from veta.ingesta.dominio.reglas import Accion, Alcance

# Tal como la declara el .prj de las capas del Marco Geoestadístico Integrado 2025 (sin código EPSG).
WKT_INEGI_INTEGRADO = (
    'PROJCS["MEXICO_ITRF_2008_LCC",GEOGCS["ITRF2008",DATUM["International_Terrestrial_Reference_Frame_2008",'
    'SPHEROID["GRS 1980",6378137,298.257222101,AUTHORITY["EPSG","7019"]],AUTHORITY["EPSG","1061"]],'
    'PRIMEM["Greenwich",0],UNIT["Degree",0.0174532925199433]],PROJECTION["Lambert_Conformal_Conic_2SP"],'
    'PARAMETER["latitude_of_origin",12],PARAMETER["central_meridian",-102],PARAMETER["standard_parallel_1",17.5],'
    'PARAMETER["standard_parallel_2",29.5],PARAMETER["false_easting",2500000],PARAMETER["false_northing",0],'
    'UNIT["metre",1,AUTHORITY["EPSG","9001"]],AXIS["Easting",EAST],AXIS["Northing",NORTH]]'
)


@pytest.mark.parametrize(
    ("crs", "esperado"),
    [
        (WKT_INEGI_INTEGRADO, True),
        ("EPSG:6372", True),
        ("EPSG:4326", False),
        ("EPSG:32613", False),
        (WKT_INEGI_INTEGRADO.replace('"central_meridian",-102', '"central_meridian",-100'), False),
        (None, False),
    ],
)
def test_solo_la_lcc_del_inegi_coincide_con_6372(crs: str | None, esperado: bool) -> None:
    assert coincide_con_6372(crs) is esperado


ESQUEMA = pa.DataFrameSchema(
    {
        "CVEGEO": pa.Column(str, pa.Check.str_matches(r"^\d{5}$")),
        "NOMGEO": pa.Column(str, pa.Check.str_length(min_value=1)),
    }
)


def test_sin_fallas_no_hay_incidencias() -> None:
    tabla = pd.DataFrame({"CVEGEO": ["32001"], "NOMGEO": ["Uno"]}, index=[7])
    assert incidencias_de_pandera(ESQUEMA, tabla) == []


def test_una_columna_faltante_detiene_el_archivo() -> None:
    (incidencia,) = incidencias_de_pandera(ESQUEMA, pd.DataFrame({"CVEGEO": ["32001"]}, index=[7]))
    assert (incidencia.regla, incidencia.accion, incidencia.alcance, incidencia.columna) == (
        "columna_faltante",
        Accion.DETENER,
        Alcance.ARCHIVO,
        "NOMGEO",
    )


def test_un_valor_que_no_cumple_detiene_su_registro_con_la_fila_del_indice() -> None:
    tabla = pd.DataFrame({"CVEGEO": ["32001", "3202"], "NOMGEO": ["Uno", "Dos"]}, index=[7, 8])
    (incidencia,) = incidencias_de_pandera(ESQUEMA, tabla)
    assert (incidencia.regla, incidencia.alcance, incidencia.fila, incidencia.columna) == (
        "valor_imposible",
        Alcance.REGISTRO,
        8,
        "CVEGEO",
    )
    assert incidencia.valor_leido == "3202"
