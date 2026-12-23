"""Integración (PostGIS real): catálogo territorial en oro (IC-15) y llave de campaña hacia la entidad.

La lectura de la plata del Marco se sustituye por un falso con geometrías sintéticas; la tubería completa
(de la entrada a oro) se prueba en tests/test_e1_territorio.py.
"""

import csv
from datetime import UTC, datetime
from decimal import Decimal
from io import StringIO

import pytest
from django.apps import apps
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.core.management import call_command
from django.db import connection, transaction

from veta.ingesta.aplicacion.consultas import EntidadLeida, MunicipioLeido
from veta.territorial.adaptadores.orm.repositorio import RepositorioTerritorioOrm
from veta.territorial.adaptadores.orm.semillas import RUTA_ENTIDADES, sembrar_entidades
from veta.territorial.adaptadores.orm.territorio import Entidad, Municipio, Territorio
from veta.territorial.aplicacion.consolidar_territorio import consolidar_territorio

pytestmark = pytest.mark.django_db(transaction=True)


def _cuadro(x: float, lado: float) -> bytes:
    poligono = Polygon(((x, 1e6), (x + lado, 1e6), (x + lado, 1e6 + lado), (x, 1e6 + lado), (x, 1e6)))
    return bytes(MultiPolygon(poligono, srid=6372).wkb)


class LectorSintetico:
    def es_marco_geoestadistico(self, version_id: int) -> bool:
        return True

    def territorio_del_marco(self, version_id: int) -> tuple[list[EntidadLeida], list[MunicipioLeido]]:
        return (
            [EntidadLeida("32", "Zacatecas", _cuadro(2_500_000, 10_000))],
            [
                MunicipioLeido("32001", "32", "001", "Municipio Ñandú", _cuadro(2_500_000, 1_000)),
                MunicipioLeido("32002", "32", "002", "Municipio Dos", _cuadro(2_501_000, 2_000)),
            ],
        )


def _version() -> int:
    """Una versión de bronce cualquiera (de ingesta, por su nombre en Django: no se importan sus modelos)."""
    call_command("cargar_fuentes", stdout=StringIO())
    conjunto = apps.get_model("ingesta", "Conjunto").objects.order_by("id").first()
    version = apps.get_model("ingesta", "Version").objects.create(
        conjunto=conjunto,
        sha256="e" * 64,
        ruta="ee/e.zip",
        nombre_original="e.zip",
        bytes=1,
        fecha_obtencion=datetime(2026, 10, 31, tzinfo=UTC),
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="procesada",
        ficha={},
    )
    return int(version.pk)


def _consolidar(version_id: int) -> object:
    return consolidar_territorio(
        version_id, lector=LectorSintetico(), repo=RepositorioTerritorioOrm(), transaccion=transaction.atomic
    )


def test_la_siembra_trae_las_entidades_del_csv_y_es_idempotente(catalogos: None) -> None:
    with RUTA_ENTIDADES.open(encoding="utf-8", newline="") as archivo:
        esperadas = {f["cve_ent"]: f["nombre"] for f in csv.DictReader(archivo)}

    sembrar_entidades()
    sembrar_entidades()

    assert dict(Entidad.objects.values_list("cve_ent", "territorio__nombre")) == esperadas
    assert Territorio.objects.filter(nivel_id="entidad").count() == len(esperadas)


def test_la_campana_apunta_a_una_entidad_del_catalogo(catalogos: None) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT convalidated FROM pg_constraint WHERE conname = 'campana_cve_ent_en_oro_entidad'"
        )
        (validada,) = cursor.fetchone()
    assert validada is True


def test_consolidar_guarda_municipios_con_padre_area_y_nombre_normalizado(catalogos: None) -> None:
    version_id = _version()
    resultado = _consolidar(version_id)

    assert resultado is not None
    municipio = Municipio.objects.select_related("territorio__padre").get(territorio__cvegeo="32001")
    assert municipio.territorio.nivel_id == "municipio"
    assert municipio.territorio.padre is not None and municipio.territorio.padre.cvegeo == "32"
    assert municipio.territorio.nombre_normalizado == "municipio nandu"
    assert municipio.area_km2 == Decimal("1.0000")
    assert municipio.geom.srid == 6372
    assert Entidad.objects.get(cve_ent="32").geom is not None
    assert municipio.version_id == version_id


def test_consolidar_dos_veces_no_duplica(catalogos: None) -> None:
    version_id = _version()
    _consolidar(version_id)
    _consolidar(version_id)
    assert Municipio.objects.count() == 2
    assert Territorio.objects.filter(nivel_id="municipio").count() == 2


def test_el_comando_de_siembra_informa(catalogos: None) -> None:
    salida = StringIO()
    call_command("cargar_territorio_base", stdout=salida)
    assert "entidades" in salida.getvalue()
