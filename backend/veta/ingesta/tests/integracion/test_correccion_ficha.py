"""Integración (PostGIS real): comando `corregir_ficha` y la guarda del disparador de bronce (ADR-041)."""

from datetime import UTC, date, datetime
from io import StringIO

import pytest
from django.apps import apps
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction

from veta.ingesta.adaptadores.orm.bronce import Conjunto, Version
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos

pytestmark = pytest.mark.django_db(transaction=True)
BitacoraOrm = apps.get_model("plataforma", "BitacoraOrm")


@pytest.fixture
def version(catalogos: None) -> Version:
    cargar_fuentes_y_conjuntos()
    conjunto = Conjunto.objects.filter(permitido=True).order_by("id").first()
    assert conjunto is not None
    ficha = {
        "fuente": conjunto.fuente.clave,
        "conjunto": conjunto.nombre,
        "version": "2025",
        "licencia": "Licencia",
        "mecanismo": "M-08",
        "fecha_obtencion": "2025-10-31",
        "fecha_publicacion": None,
        "fecha_corte": None,
        "url_origen": None,
    }
    return Version.objects.create(
        conjunto=conjunto,
        sha256="c" * 64,
        ruta=f"cc/{'c' * 64}.zip",
        nombre_original="x.zip",
        bytes=10,
        fecha_obtencion=datetime(2025, 10, 31, tzinfo=UTC),
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="recibida",
        ficha=ficha,
    )


def test_el_comando_corrige_la_ficha_y_deja_bitacora(version: Version) -> None:
    salida = StringIO()
    call_command(
        "corregir_ficha",
        str(version.pk),
        "--fecha-obtencion",
        "2026-10-31",
        "--fecha-corte",
        "2025-07-31",
        "--motivo",
        "Error de captura del año",
        stdout=salida,
    )

    corregida = Version.objects.get(pk=version.pk)
    assert corregida.fecha_obtencion.date() == date(2026, 10, 31)
    assert corregida.fecha_corte == date(2025, 7, 31)
    assert (corregida.ficha["fecha_obtencion"], corregida.ficha["fecha_corte"]) == (
        "2026-10-31",
        "2025-07-31",
    )
    assert corregida.sha256 == version.sha256
    entrada = BitacoraOrm.objects.get(accion_id="cambio", objeto_tipo="bronce.version", objeto_id=version.pk)
    assert entrada.detalle["antes"] == {"fecha_obtencion": "2025-10-31", "fecha_corte": None}
    assert entrada.detalle["despues"] == {"fecha_obtencion": "2026-10-31", "fecha_corte": "2025-07-31"}
    assert entrada.detalle["motivo"] == "Error de captura del año"
    assert "corregida" in salida.getvalue()


def test_sin_motivo_no_se_corrige(version: Version) -> None:
    with pytest.raises(CommandError, match="motivo"):
        call_command("corregir_ficha", str(version.pk), "--fecha-obtencion", "2026-10-31")


def test_fuera_del_modo_correccion_la_ficha_sigue_inmutable(version: Version) -> None:
    with pytest.raises(IntegrityError, match="inmutable"), transaction.atomic():
        Version.objects.filter(pk=version.pk).update(ficha={"version": "otra"})


def test_ni_en_modo_correccion_cambia_la_huella(version: Version) -> None:
    with pytest.raises(IntegrityError, match="inmutable"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('veta.correccion_ficha', 'on', true)")
        Version.objects.filter(pk=version.pk).update(sha256="d" * 64)
