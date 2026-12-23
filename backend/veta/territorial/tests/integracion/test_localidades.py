"""Integración (PostGIS real): localidades en oro, con su municipio, punto y población 2020."""

from datetime import UTC, datetime
from io import StringIO

import pytest
from django.apps import apps
from django.contrib.gis.geos import MultiPolygon, Point, Polygon
from django.core.management import call_command
from django.db import transaction

from veta.ingesta.aplicacion.consultas import LocalidadLeida
from veta.territorial.adaptadores.orm.repositorio import RepositorioTerritorioOrm
from veta.territorial.adaptadores.orm.territorio import Localidad, Territorio
from veta.territorial.aplicacion.consolidar_localidades import MunicipioInexistente, consolidar_localidades

pytestmark = pytest.mark.django_db(transaction=True)


def _version(sha: str) -> int:
    call_command("cargar_fuentes", stdout=StringIO())
    conjunto = apps.get_model("ingesta", "Conjunto").objects.order_by("id").first()
    return int(
        apps.get_model("ingesta", "Version")
        .objects.create(
            conjunto=conjunto,
            sha256=sha * 64,
            ruta="x/x.zip",
            nombre_original="x.zip",
            bytes=1,
            fecha_obtencion=datetime(2026, 10, 31, tzinfo=UTC),
            mecanismo_usado_id="M-08",
            obtenido_por="sistema",
            estado_id="procesada",
            ficha={},
        )
        .pk
    )


def _municipio(version_id: int) -> None:
    cuadro = MultiPolygon(Polygon(((0, 0), (1000, 0), (1000, 1000), (0, 1000), (0, 0))), srid=6372)
    RepositorioTerritorioOrm().guardar_municipio(
        "32001", "32", "001", "Municipio Uno", bytes(cuadro.wkb), version_id
    )


class LectorSintetico:
    def __init__(self, localidades: list[LocalidadLeida]) -> None:
        self.localidades = localidades

    def es_iter2020(self, version_id: int) -> bool:
        return True

    def localidades_del_iter(self, version_id: int) -> list[LocalidadLeida]:
        return self.localidades


LOCALIDADES = [
    LocalidadLeida("320010001", "32001", "Localidad Ñandú", bytes(Point(500, 500, srid=6372).wkb), 250),
    LocalidadLeida("320010002", "32001", "Ranchería Dos", None, None),
]


def _consolidar(version_id: int, localidades: list[LocalidadLeida] = LOCALIDADES) -> int | None:
    return consolidar_localidades(
        version_id,
        lector=LectorSintetico(localidades),
        repo=RepositorioTerritorioOrm(),
        transaccion=transaction.atomic,
    )


def test_localidades_con_municipio_punto_y_poblacion(catalogos: None) -> None:
    _municipio(_version("a"))
    version_iter = _version("b")

    assert _consolidar(version_iter) == 2

    primera = Localidad.objects.select_related("territorio__padre").get(territorio__cvegeo="320010001")
    assert primera.territorio.nivel_id == "localidad"
    assert primera.territorio.padre is not None and primera.territorio.padre.cvegeo == "32001"
    assert primera.territorio.nombre_normalizado == "localidad nandu"
    assert primera.punto is not None
    assert (primera.poblacion_2020, primera.punto.srid, primera.version_id) == (250, 6372, version_iter)
    segunda = Localidad.objects.get(territorio__cvegeo="320010002")
    assert (segunda.punto, segunda.poblacion_2020, segunda.ambito_id) == (None, None, None)


def test_consolidar_dos_veces_actualiza_sin_duplicar(catalogos: None) -> None:
    _municipio(_version("a"))
    version_iter = _version("b")
    _consolidar(version_iter)

    cambiada = [LocalidadLeida("320010001", "32001", "Nombre corregido", None, 260), LOCALIDADES[1]]
    _consolidar(version_iter, cambiada)

    assert Territorio.objects.filter(nivel_id="localidad").count() == 2
    localidad = Localidad.objects.select_related("territorio").get(territorio__cvegeo="320010001")
    assert (localidad.territorio.nombre, localidad.poblacion_2020) == ("Nombre corregido", 260)


def test_sin_municipio_no_se_escribe_ninguna_localidad(catalogos: None) -> None:
    with pytest.raises(MunicipioInexistente):
        _consolidar(_version("b"))
    assert Localidad.objects.count() == 0
