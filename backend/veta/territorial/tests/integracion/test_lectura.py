"""Integración (PostGIS real): vistas de lectura (ADR-014) sobre datos sintéticos.

- `lectura.indicador_territorio`: valor estatal, diferencia, lugar según el sentido (el mismo que calcula el
  dominio), fuente y fechas.
- `lectura.geometria`: municipios y entidad en EPSG:4326, en dos niveles de detalle, sin huecos entre
  municipios vecinos.
- El rol de la aplicación puede refrescarlas (permiso MAINTAIN), sin ser dueño.
"""

from datetime import date
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from django.db import connection

from veta.territorial.dominio.comparacion import lugar_estatal
from veta.territorial.tests.integracion.datos_sinteticos import CIFRAS, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def datos(catalogos: None) -> int:
    return sembrar_lectura()


def _filas(clave: str) -> dict[str, dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT l.cvegeo, l.valor, l.valor_estatal, l.diferencia_estatal, l.lugar_estatal, l.fuente,
                      l.fecha_corte, l.marcas, l.periodo_anterior, l.metodologia_nota, l.nivel
               FROM lectura.indicador_territorio l JOIN oro.indicador i ON i.id = l.indicador_id
               WHERE i.clave = %s""",
            [clave],
        )
        columnas = [c[0] for c in cursor.description]
        return {f[0]: dict(zip(columnas, f, strict=True)) for f in cursor.fetchall()}


@pytest.mark.parametrize(
    ("clave", "sentido"), [("I-090.PCN_VPH_INTER", "mas_es_mejor"), ("I-047.PCN_DESP_INSEG", "mas_es_peor")]
)
def test_lugar_estatal_igual_al_del_dominio(datos: int, clave: str, sentido: str) -> None:
    filas = _filas(clave)
    municipios = {c: f["valor"] for c, f in filas.items() if f["nivel"] == "municipio"}
    esperado = lugar_estatal(municipios, sentido)
    assert {c: filas[c]["lugar_estatal"] for c in municipios} == esperado
    assert filas["32"]["lugar_estatal"] is None


def test_valor_estatal_diferencia_fuente_y_fecha(datos: int) -> None:
    filas = _filas("I-090.PCN_VPH_INTER")
    municipio = filas["32001"]
    assert municipio["valor_estatal"] == Decimal(CIFRAS["32"])
    assert municipio["diferencia_estatal"] == Decimal(CIFRAS["32001"]) - Decimal(CIFRAS["32"])
    assert (municipio["fuente"], municipio["fecha_corte"]) == ("INEGI", date(2025, 10, 15))
    assert municipio["periodo_anterior"] is None
    assert "2020" in municipio["metodologia_nota"]
    assert filas["32002"]["marcas"] == ["precision_baja"]


def test_geometria_en_4326_con_dos_niveles_y_sin_huecos(datos: int) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT nivel_detalle, count(*), bool_and(ST_IsValid(geom_4326)), max(ST_SRID(geom_4326))
               FROM lectura.geometria GROUP BY nivel_detalle ORDER BY nivel_detalle"""
        )
        assert cursor.fetchall() == [(1, 4, True, 4326), (2, 4, True, 4326)]
        # Municipios vecinos siguen tocándose después de simplificar (sin huecos entre ellos).
        cursor.execute(
            """SELECT ST_Intersects(a.geom_4326, b.geom_4326)
               FROM lectura.geometria a JOIN lectura.geometria b USING (nivel_detalle)
               JOIN oro.territorio ta ON ta.id = a.territorio_id
               JOIN oro.territorio tb ON tb.id = b.territorio_id
               WHERE ta.cvegeo = '32001' AND tb.cvegeo = '32002'"""
        )
        assert all(f[0] for f in cursor.fetchall())


def test_la_aplicacion_refresca_sin_ser_duena(datos: int, conexion_app: psycopg.Connection[Any]) -> None:
    for vista in ("lectura.indicador_territorio", "lectura.geometria"):
        conexion_app.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {vista}")
        # La vista sale de una lista fija del código, no de un dato externo.
        fila = conexion_app.execute(f"SELECT count(*) FROM {vista}").fetchone()  # noqa: S608
        assert fila is not None and fila[0] > 0


def test_los_suscriptores_de_refresco_estan_registrados() -> None:
    from veta.plataforma.aplicacion.eventos import suscriptores

    assert "territorial.refrescar_lectura" in [
        n for n, _ in suscriptores.suscriptores("oro.indicadores_actualizados")
    ]
    assert "territorial.refrescar_lectura" in [
        n for n, _ in suscriptores.suscriptores("oro.territorio_actualizado")
    ]
