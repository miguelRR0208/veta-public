"""Datos sintéticos para las pruebas de lectura y de la API de territorial (sin personas ni cifras reales).

La entidad 32 (sembrada con el catálogo base) con geometría, tres municipios cuadrados vecinos y dos
indicadores de la EIC con valores para la entidad y los municipios: uno «más es mejor» (internet) y uno
«más es peor» (desplazamiento). El Municipio 2 lleva la marca de precisión baja.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO

from django.apps import apps
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.core.management import call_command

from veta.territorial.adaptadores.orm.indicadores import Indicador, Metodologia
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.repositorio import RepositorioTerritorioOrm
from veta.territorial.adaptadores.orm.semillas_indicadores import cargar_indicadores
from veta.territorial.adaptadores.orm.territorio import Territorio
from veta.territorial.adaptadores.orm.valores import IndicadorValor

CIFRAS = {"32": "70.20", "32001": "75.70", "32002": "40.10", "32003": "75.70"}
INDICADORES = ("I-090.PCN_VPH_INTER", "I-047.PCN_DESP_INSEG")


def _cuadro(x: float, lado: float = 10_000) -> bytes:
    p = Polygon(((x, 1e6), (x + lado, 1e6), (x + lado, 1e6 + lado), (x, 1e6 + lado), (x, 1e6)))
    return bytes(MultiPolygon(p, srid=6372).wkb)


def sembrar_lectura() -> int:
    """Siembra los datos y refresca las vistas; devuelve el id de la versión sintética de la EIC."""
    call_command("cargar_fuentes", stdout=StringIO())
    cargar_indicadores()
    conjunto = apps.get_model("ingesta", "Conjunto").objects.get(
        nombre__startswith="Encuesta Intercensal 2025"
    )
    version = apps.get_model("ingesta", "Version").objects.create(
        conjunto=conjunto,
        sha256="f" * 64,
        ruta="ff/f.zip",
        nombre_original="eic.zip",
        bytes=1,
        fecha_obtencion=datetime(2026, 10, 30, tzinfo=UTC),
        fecha_corte=date(2025, 10, 15),
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="procesada",
        ficha={},
    )
    repo = RepositorioTerritorioOrm()
    repo.guardar_entidad("32", "Zacatecas", _cuadro(2_500_000, 30_000), version.pk)
    for n, x in ((1, 2_500_000), (2, 2_510_000), (3, 2_520_000)):
        repo.guardar_municipio(f"3200{n}", "32", f"00{n}", f"Municipio {n}", _cuadro(x), version.pk)
    for clave in INDICADORES:
        indicador = Indicador.objects.get(clave=clave)
        metodologia = Metodologia.objects.get(indicador=indicador)
        for cvegeo, cifra in CIFRAS.items():
            IndicadorValor.objects.create(
                indicador=indicador,
                territorio=Territorio.objects.get(cvegeo=cvegeo),
                periodo_inicio=date(2025, 10, 15),
                periodo_fin=date(2025, 10, 15),
                periodo_etiqueta="2025",
                metodologia=metodologia,
                valor=Decimal(cifra),
                cv=Decimal("2"),
                origen_id="publicado",
                marcas=["precision_baja"] if cvegeo == "32002" else None,
                version=version,
            )
    refrescar_lectura()
    return int(version.pk)
