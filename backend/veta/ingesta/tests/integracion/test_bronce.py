"""Integración (PostGIS real): tablas de bronce, sus reglas en la base y la siembra de fuentes y conjuntos.

Bronce es la raíz del linaje: una versión no se edita (solo cambia su estado) ni se borra con el rol de la
aplicación. Los conteos se calculan de los CSV semilla, no se escriben de antemano.
"""

from datetime import UTC, datetime
from io import StringIO
from typing import Any

import psycopg
import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from veta.ingesta.adaptadores.orm.bronce import Conjunto, Fuente, Version
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos, leer_conjuntos, leer_fuentes

pytestmark = pytest.mark.django_db
HUELLA = "a" * 64


@pytest.fixture
def sembrado(catalogos: None) -> None:
    cargar_fuentes_y_conjuntos()


def _version(conjunto: Conjunto, **campos: Any) -> Version:
    valores: dict[str, Any] = {
        "conjunto": conjunto,
        "sha256": HUELLA,
        "ruta": f"{HUELLA[:2]}/{HUELLA}.zip",
        "nombre_original": "prueba.zip",
        "bytes": 10,
        "fecha_obtencion": datetime(2026, 10, 30, tzinfo=UTC),
        "mecanismo_usado_id": "M-08",
        "obtenido_por": "sistema",
        "estado_id": "recibida",
        "ficha": {"fuente": "F-01"},
        **campos,
    }
    return Version.objects.create(**valores)


def _un_conjunto() -> Conjunto:
    return Conjunto.objects.order_by("id").first()  # type: ignore[return-value]


# --- Siembra


def test_la_siembra_es_idempotente_y_completa(sembrado: None) -> None:
    assert Fuente.objects.count() == len(leer_fuentes())
    assert Conjunto.objects.count() == len(leer_conjuntos())

    segunda = cargar_fuentes_y_conjuntos()

    assert (segunda.creados, segunda.actualizados) == (0, 0)


def test_la_siembra_actualiza_lo_que_cambio_en_el_csv(sembrado: None) -> None:
    fuente = Fuente.objects.get(clave=leer_fuentes()[0].clave)
    Fuente.objects.filter(pk=fuente.pk).update(institucion="Otro nombre")

    resultado = cargar_fuentes_y_conjuntos()

    assert resultado.actualizados == 1
    assert Fuente.objects.get(pk=fuente.pk).institucion == leer_fuentes()[0].institucion


def test_comando_cargar_fuentes_informa_el_resultado(catalogos: None) -> None:
    salida = StringIO()
    call_command("cargar_fuentes", stdout=salida)
    assert "creados" in salida.getvalue()


def test_un_nivel_fuera_del_catalogo_se_rechaza(catalogos: None) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Fuente.objects.create(clave="F-99", institucion="X", nivel_id="galactico", licencia="x")


# --- Reglas de la base sobre bronce.version


def test_huella_invalida_se_rechaza(sembrado: None) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        _version(_un_conjunto(), sha256="no-es-una-huella")


def test_tamano_cero_se_rechaza(sembrado: None) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        _version(_un_conjunto(), bytes=0)


def test_la_huella_es_unica(sembrado: None) -> None:
    _version(_un_conjunto())
    with pytest.raises(IntegrityError), transaction.atomic():
        _version(_un_conjunto())


def test_el_estado_de_una_version_si_cambia(sembrado: None) -> None:
    version = _version(_un_conjunto())
    Version.objects.filter(pk=version.pk).update(estado_id="procesada")
    assert Version.objects.get(pk=version.pk).estado_id == "procesada"


@pytest.mark.parametrize(
    "cambio",
    [{"sha256": "b" * 64}, {"bytes": 11}, {"ficha": {"fuente": "F-02"}}, {"nombre_original": "otro.zip"}],
)
def test_lo_demas_de_una_version_no_cambia(sembrado: None, cambio: dict[str, Any]) -> None:
    version = _version(_un_conjunto())
    with pytest.raises(IntegrityError, match="inmutable"), transaction.atomic():
        Version.objects.filter(pk=version.pk).update(**cambio)


def test_veta_app_no_borra_versiones(sembrado: None, conexion_app: psycopg.Connection[Any]) -> None:
    for sentencia in ("DELETE FROM bronce.version", "TRUNCATE bronce.version"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conexion_app.execute(sentencia)
        conexion_app.rollback()


def test_str_muestra_claves_sin_contenido(sembrado: None) -> None:
    conjunto = _un_conjunto()
    assert str(conjunto.fuente) == f"{conjunto.fuente.clave} {conjunto.fuente.siglas or ''}".strip()
    assert str(conjunto) == f"{conjunto.fuente.clave} · {conjunto.nombre}"
    assert str(_version(conjunto)) == f"{conjunto.nombre} [{HUELLA[:12]}]"


# --- Linaje para otros módulos (consultas de ingesta)


def test_linaje_de_una_version(sembrado: None) -> None:
    from veta.ingesta.adaptadores.orm.consultas import LectorTerritorioPlataOrm

    conjunto = _un_conjunto()
    version = _version(conjunto, fecha_corte=datetime(2025, 10, 15, tzinfo=UTC).date())
    linaje = LectorTerritorioPlataOrm().linaje_de_version(version.pk)
    assert linaje is not None
    assert (linaje.fuente_clave, linaje.licencia) == (conjunto.fuente.clave, conjunto.fuente.licencia)
    assert (linaje.conjunto, linaje.sha256, linaje.nombre_original) == (conjunto.nombre, HUELLA, "prueba.zip")
    assert (linaje.bytes, linaje.mecanismo, str(linaje.fecha_corte)) == (10, "M-08", "2025-10-15")
    assert linaje.fecha_publicacion is None
    assert LectorTerritorioPlataOrm().linaje_de_version(999_999_999) is None
