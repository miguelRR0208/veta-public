"""Integración: el marco electoral y sus secciones en oro con el ORM y PostGIS (ADR-018, ADR-027).

Municipios y secciones sintéticos (cuadros en EPSG:6372); la lectura de plata se sustituye por un falso.
"""

from datetime import UTC, date, datetime
from io import StringIO

import pytest
from django.apps import apps
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.core.management import call_command
from django.db import IntegrityError, transaction

from veta.ingesta.aplicacion.consultas import LinajeVersion, SeccionLeida
from veta.territorial.adaptadores.orm.electoral import MarcoElectoral, Seccion
from veta.territorial.adaptadores.orm.repositorio import RepositorioTerritorioOrm
from veta.territorial.adaptadores.orm.repositorio_electoral import RepositorioMarcoOrm
from veta.territorial.aplicacion.consolidar_marco import consolidar_marco_electoral

pytestmark = pytest.mark.django_db(transaction=True)


def _cuadro(x: float, lado: float = 1_000) -> bytes:
    p = Polygon(((x, 1e6), (x + lado, 1e6), (x + lado, 1e6 + lado), (x, 1e6 + lado), (x, 1e6)))
    return bytes(MultiPolygon(p, srid=6372).wkb)


class LectorFalso:
    def __init__(self, version_id: int, secciones: list[SeccionLeida]) -> None:
        self.version_id = version_id
        self.secciones = secciones

    def es_secciones_ine(self, version_id: int) -> bool:
        return version_id == self.version_id

    def secciones_ine(self, version_id: int) -> list[SeccionLeida]:
        return self.secciones

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        return LinajeVersion(
            "F-18",
            "INE",
            "INE",
            "Libre uso",
            None,
            "mgs_32",
            "mgs_32.zip",
            "a" * 64,
            1,
            "M-08",
            None,
            date(2025, 12, 15),
            datetime(2026, 10, 31, tzinfo=UTC),
        )


def _version() -> int:
    call_command("cargar_fuentes", stdout=StringIO())
    conjunto = apps.get_model("ingesta", "Conjunto").objects.get(
        nombre__startswith="Marco geográfico electoral"
    )
    version = apps.get_model("ingesta", "Version").objects.create(
        conjunto=conjunto,
        sha256="e" * 64,
        ruta="ee/e.zip",
        nombre_original="mgs_32.zip",
        bytes=1,
        fecha_obtencion=datetime(2026, 10, 31, tzinfo=UTC),
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="procesada",
        ficha={},
    )
    repo = RepositorioTerritorioOrm()
    repo.guardar_entidad("32", "Zacatecas", _cuadro(2_500_000, 30_000), version.pk)
    repo.guardar_municipio("32009", "32", "009", "Municipio Nueve", _cuadro(2_500_000, 10_000), version.pk)
    repo.guardar_municipio(
        "32056", "32", "056", "Municipio Cincuenta y seis", _cuadro(2_510_000, 10_000), version.pk
    )
    return int(version.pk)


def test_consolida_el_marco_y_sus_secciones_sin_duplicar(catalogos: None) -> None:
    version_id = _version()
    secciones = [
        SeccionLeida("32", 114, "32009", 1, 18, "3", _cuadro(2_500_000)),
        SeccionLeida("32", 1791, "32056", 2, 1, "2", _cuadro(2_510_000)),
    ]
    lector = LectorFalso(version_id, secciones)

    for _ in range(2):
        consolidar_marco_electoral(
            version_id, repo=RepositorioMarcoOrm(), lector=lector, transaccion=transaction.atomic
        )

    (marco,) = MarcoElectoral.objects.all()
    assert (marco.entidad_id, marco.acuerdo, marco.secciones, marco.distritos_locales) == (
        "32",
        "mgs_32 INE, sin acuerdo identificado",
        2,
        2,
    )
    assert marco.vigente_desde == date(2025, 12, 15)
    assert marco.vigente_hasta is None
    filas = list(Seccion.objects.order_by("seccion").select_related("municipio__territorio"))
    assert [(s.seccion, s.municipio.territorio.cvegeo, s.distrito_local) for s in filas] == [
        (114, "32009", 18),
        (1791, "32056", 1),
    ]
    assert filas[0].tipo is None  # el código del INE no pasa a oro hasta confirmar qué significa
    geom = filas[0].geom
    assert geom is not None
    assert (geom.srid, geom.geom_type) == (6372, "MultiPolygon")


def test_una_seccion_no_se_repite_en_el_mismo_marco(catalogos: None) -> None:
    version_id = _version()
    consolidar_marco_electoral(
        version_id,
        repo=RepositorioMarcoOrm(),
        lector=LectorFalso(version_id, [SeccionLeida("32", 114, "32009", 1, 18, "3", _cuadro(2_500_000))]),
        transaccion=transaction.atomic,
    )
    seccion = Seccion.objects.get()
    with pytest.raises(IntegrityError), transaction.atomic():
        Seccion.objects.create(
            marco=seccion.marco, entidad_id="32", seccion=114, municipio=seccion.municipio, geom=None
        )
