"""Seguridad por fila por campaña (RT-05, ADR-025). Ver veta/plataforma/adaptadores/orm/seguridad.py.

- campana.actuales(): campañas del contexto (veta.campanas); arreglo vacío si no hay contexto.
- campana.usuario_actual(): usuario del contexto (veta.usuario_id); nulo si no hay contexto.
- campana.miembro: el usuario ve sus propias membresías (para elegir campaña activa) y las de la campaña
  del contexto; solo escribe en la campaña del contexto.
- campana.campana: el usuario ve el nombre de las campañas en las que es miembro activo y la del contexto;
  solo escribe en la del contexto. Sus datos privados (las demás tablas) siguen la política genérica.
"""

from django.db import migrations

from veta.plataforma.adaptadores.orm.seguridad import HabilitarRLS

FUNCIONES = [
    """
    CREATE OR REPLACE FUNCTION campana.actuales() RETURNS bigint[]
    LANGUAGE sql STABLE PARALLEL SAFE AS $$
        SELECT coalesce(
            string_to_array(nullif(current_setting('veta.campanas', true), ''), ',')::bigint[],
            '{}'::bigint[]
        )
    $$;
    """,
    """
    CREATE OR REPLACE FUNCTION campana.usuario_actual() RETURNS bigint
    LANGUAGE sql STABLE PARALLEL SAFE AS $$
        SELECT nullif(current_setting('veta.usuario_id', true), '')::bigint
    $$;
    """,
    "GRANT EXECUTE ON FUNCTION campana.actuales(), campana.usuario_actual() TO veta_app;",
]

QUITAR_FUNCIONES = [
    "DROP FUNCTION IF EXISTS campana.usuario_actual();",
    "DROP FUNCTION IF EXISTS campana.actuales();",
]

MIEMBRO_USANDO = "campana_id = ANY (campana.actuales()) OR usuario_id = campana.usuario_actual()"
CAMPANA_USANDO = (
    "id = ANY (campana.actuales()) OR EXISTS ("
    "SELECT 1 FROM campana.miembro m WHERE m.campana_id = campana.campana.id "
    "AND m.usuario_id = campana.usuario_actual() AND m.activo)"
)


class Migration(migrations.Migration):
    dependencies = [("plataforma", "0002_catalogos_y_campana")]

    operations = [
        migrations.RunSQL(sql=FUNCIONES, reverse_sql=QUITAR_FUNCIONES),
        HabilitarRLS(
            "campana.miembro",
            usando=MIEMBRO_USANDO,
            verificar="campana_id = ANY (campana.actuales())",
        ),
        HabilitarRLS(
            "campana.campana",
            columna="id",
            usando=CAMPANA_USANDO,
            verificar="id = ANY (campana.actuales())",
        ),
    ]
