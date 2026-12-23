"""Integración (PostGIS real): funciones SQL de contexto, permisos de veta_app, backend con esquemas,
reserva de ids y comportamiento de las semillas que depende de la base."""

from io import StringIO
from pathlib import Path
from typing import Any

import psycopg
import pytest
from django.core.management import call_command
from django.db import connection, transaction

from veta.plataforma.adaptadores.orm.campana import reservar_id_campana
from veta.plataforma.adaptadores.orm.catalogos import DomCargo
from veta.plataforma.adaptadores.orm.semillas import cargar_dominios

pytestmark = pytest.mark.django_db


def _uno(sql: str, params: list[Any] | None = None) -> Any:
    with connection.cursor() as cursor:
        cursor.execute(sql, params or [])
        return cursor.fetchone()[0]


# --- Funciones SQL de la migración 0003


def test_sin_contexto_las_funciones_dan_vacio_y_nulo() -> None:
    with transaction.atomic():
        assert _uno("SELECT campana.actuales()") == []
        assert _uno("SELECT campana.usuario_actual()") is None


def test_las_funciones_leen_el_contexto_local() -> None:
    with transaction.atomic():
        _uno("SELECT set_config('veta.campanas', '4,15', true)")
        _uno("SELECT set_config('veta.usuario_id', '9', true)")
        assert _uno("SELECT campana.actuales()") == [4, 15]
        assert _uno("SELECT campana.usuario_actual()") == 9


# --- Permisos de veta_app (migración 0001)


@pytest.mark.parametrize(
    "sentencia",
    [
        "CREATE TABLE campana.intrusa (id int)",
        "TRUNCATE campana.miembro",
        "ALTER TABLE campana.miembro ADD COLUMN x int",
        "DROP TABLE campana.miembro",
        "CREATE SCHEMA intruso",
    ],
)
def test_veta_app_no_cambia_la_estructura(conexion_app: psycopg.Connection[Any], sentencia: str) -> None:
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conexion_app.execute(sentencia)


def test_veta_app_no_es_superusuario_ni_evade_la_seguridad(conexion_app: psycopg.Connection[Any]) -> None:
    fila = conexion_app.execute(
        "SELECT rolsuper, rolbypassrls, rolcreatedb FROM pg_roles WHERE rolname = current_user"
    ).fetchone()
    assert fila == (False, False, False)


# --- Backend con esquemas


def test_introspeccion_lista_tablas_de_los_esquemas_y_de_public() -> None:
    nombres = connection.introspection.table_names()
    assert 'campana"."miembro' in nombres
    assert 'oro"."dom_cargo' in nombres
    assert "auth_user" in nombres


def test_introspeccion_solo_incluye_vistas_si_se_piden() -> None:
    with connection.cursor() as cursor:
        cursor.execute("CREATE VIEW lectura.vista_prueba AS SELECT 1 AS uno")
    assert 'lectura"."vista_prueba' not in connection.introspection.table_names()
    assert 'lectura"."vista_prueba' in connection.introspection.table_names(include_views=True)


# --- Reserva de id de campaña


def test_reservar_id_da_enteros_crecientes_y_distintos() -> None:
    primero, segundo = reservar_id_campana(), reservar_id_campana()
    assert isinstance(primero, int)
    assert segundo > primero


# --- Semillas


def _csv(tmp_path: Path, filas: str) -> Path:
    ruta = tmp_path / "dominios.csv"
    ruta.write_text("catalogo,clave,nombre,orden\n" + filas, encoding="utf-8")
    return ruta


def test_semillas_rechazan_claves_repetidas_sin_cargar_nada(tmp_path: Path) -> None:
    ruta = _csv(tmp_path, "dom_cargo,gubernatura,Gubernatura,1\ndom_cargo,gubernatura,Otra,2\n")
    with pytest.raises(ValueError, match="repetidas"):
        cargar_dominios(ruta)
    assert DomCargo.objects.count() == 0


def test_semillas_actualizan_cambios_y_desactivan_lo_que_salio(tmp_path: Path) -> None:
    cargar_dominios(
        _csv(tmp_path, "dom_cargo,gubernatura,Gubernatura,1\ndom_cargo,ayuntamiento,Ayuntamiento,2\n")
    )
    r = cargar_dominios(_csv(tmp_path, "dom_cargo,gubernatura,Gubernatura del estado,1\n"))
    assert (r.creados, r.actualizados, r.desactivados) == (0, 1, 1)
    assert DomCargo.objects.get(clave="gubernatura").nombre == "Gubernatura del estado"
    assert DomCargo.objects.get(clave="ayuntamiento").activo is False


def test_comando_cargar_catalogos_informa_el_resultado() -> None:
    salida = StringIO()
    call_command("cargar_catalogos", stdout=salida)
    assert "creados" in salida.getvalue()
    assert "0 desactivados" in salida.getvalue()
