"""RT-05 y RF-G-02: aislamiento por campaña en la base, no solo en las pantallas.

La primera prueba es genérica: recorre el catálogo de PostgreSQL y exige seguridad por fila activa, forzada
y con política en TODA tabla que tenga campana_id (en cualquier esquema) y en todas las del esquema campana.
Las tablas futuras quedan cubiertas solas. Las demás prueban el comportamiento con el rol veta_app.
"""

from typing import Any

import psycopg
import pytest
from django.db import IntegrityError, connection

from veta.plataforma.adaptadores.orm.campana import Campana
from veta.plataforma.adaptadores.orm.seguridad import POLITICA, contexto_seguridad

TABLAS_CON_CAMPANA = """
    SELECT DISTINCT n.nspname || '.' || c.relname
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    LEFT JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'campana_id' AND NOT a.attisdropped
    WHERE c.relkind IN ('r', 'p')
      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND (a.attname IS NOT NULL OR n.nspname = 'campana')
"""

ESTADO_RLS = """
    SELECT c.relrowsecurity, c.relforcerowsecurity,
           EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid AND p.polname = %s)
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname || '.' || c.relname = %s
"""


def _como_app(conexion: psycopg.Connection[Any], usuario_id: int | None, campanas: list[int]) -> None:
    conexion.execute(
        "SELECT set_config('veta.usuario_id', %s, false), set_config('veta.campanas', %s, false)",
        ["" if usuario_id is None else str(usuario_id), ",".join(map(str, campanas))],
    )


def _ids(conexion: psycopg.Connection[Any], sql: str) -> set[int]:
    return {fila[0] for fila in conexion.execute(sql).fetchall()}


@pytest.mark.django_db
def test_toda_tabla_con_campana_id_tiene_seguridad_por_fila_forzada() -> None:
    with connection.cursor() as cursor:
        cursor.execute(TABLAS_CON_CAMPANA)
        tablas = sorted(f[0] for f in cursor.fetchall())
        assert "campana.miembro" in tablas, "La consulta no encontró tablas: no estaría revisando nada"
        sin_proteccion = []
        for tabla in tablas:
            cursor.execute(ESTADO_RLS, [POLITICA, tabla])
            activa, forzada, con_politica = cursor.fetchone()
            if not (activa and forzada and con_politica):
                sin_proteccion.append(tabla)
    assert sin_proteccion == [], f"Sin seguridad por fila forzada ni política {POLITICA}: {sin_proteccion}"


def test_veta_app_solo_lee_la_campana_del_contexto(crear_usuario, crear_campana, conexion_app) -> None:
    ua, ub = crear_usuario("operador-a"), crear_usuario("operador-b")
    a = crear_campana("Campaña A", miembros=(ua,))
    b = crear_campana("Campaña B", anio=2030, miembros=(ub,))

    _como_app(conexion_app, ua.pk, [a.pk])
    assert _ids(conexion_app, "SELECT id FROM campana.campana") == {a.pk}
    assert _ids(conexion_app, "SELECT campana_id FROM campana.miembro") == {a.pk}

    _como_app(conexion_app, ub.pk, [b.pk])
    assert _ids(conexion_app, "SELECT id FROM campana.campana") == {b.pk}
    assert _ids(conexion_app, "SELECT campana_id FROM campana.miembro") == {b.pk}


def test_sin_contexto_veta_app_no_ve_filas(crear_usuario, crear_campana, conexion_app) -> None:
    crear_campana("Campaña A", miembros=(crear_usuario("operador-a"),))
    _como_app(conexion_app, None, [])
    assert _ids(conexion_app, "SELECT id FROM campana.campana") == set()
    assert _ids(conexion_app, "SELECT id FROM campana.miembro") == set()


def test_miembro_de_dos_campanas_solo_ve_datos_de_la_activa(
    crear_usuario, crear_campana, conexion_app
) -> None:
    """Con A activa ve el nombre de B (para cambiar de campaña) y su propia membresía en B, nada más."""
    uab, ub = crear_usuario("operador-ab"), crear_usuario("operador-b")
    a = crear_campana("Campaña A", miembros=(uab,))
    b = crear_campana("Campaña B", anio=2030, miembros=(uab, ub))

    _como_app(conexion_app, uab.pk, [a.pk])
    miembros_b = conexion_app.execute(
        "SELECT usuario_id FROM campana.miembro WHERE campana_id = %s", [b.pk]
    ).fetchall()
    assert [f[0] for f in miembros_b] == [uab.pk]
    assert _ids(conexion_app, "SELECT id FROM campana.campana") == {a.pk, b.pk}


def test_veta_app_no_escribe_en_otra_campana(crear_usuario, crear_campana, conexion_app) -> None:
    ua, ub = crear_usuario("operador-a"), crear_usuario("operador-b")
    a = crear_campana("Campaña A", miembros=(ua,))
    b = crear_campana("Campaña B", anio=2030, miembros=(ub,))

    _como_app(conexion_app, ua.pk, [a.pk])
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conexion_app.execute(
            "INSERT INTO campana.miembro (campana_id, usuario_id, rol, activo, creado_en, actualizado_en) "
            "VALUES (%s, %s, 'operador', true, now(), now())",
            [b.pk, ua.pk],
        )
    cambiadas = conexion_app.execute("UPDATE campana.campana SET nombre = 'x' WHERE id = %s", [b.pk]).rowcount
    assert cambiadas == 0


def test_la_seguridad_forzada_aplica_tambien_al_dueno(crear_campana) -> None:
    """El ORM de pruebas corre como veta_owner: sin contexto tampoco ve campañas."""
    a = crear_campana("Campaña A")
    assert Campana.objects.count() == 0
    with contexto_seguridad(None, [a.pk]):
        assert list(Campana.objects.values_list("id", flat=True)) == [a.pk]


def test_exclusividad_se_cumple_aunque_la_otra_campana_no_sea_visible(crear_campana) -> None:
    crear_campana("Campaña A")
    with pytest.raises(IntegrityError):
        crear_campana("Campaña A2")
