"""Seguridad de las tablas de operación (RT-05, RT-07, ADR-025).

- bitacora y aviso tienen campana_id nulo para los registros del sistema: la política deja ver y escribir
  los del sistema y los de la campaña del contexto.
- bitacora es de solo inserción para veta_app: sin UPDATE, DELETE ni TRUNCATE.
"""

from django.db import migrations

from veta.plataforma.adaptadores.orm.seguridad import HabilitarRLS

CAMPANA_O_SISTEMA = "campana_id IS NULL OR campana_id = ANY (campana.actuales())"


class Migration(migrations.Migration):
    dependencies = [("plataforma", "0004_operacion")]

    operations = [
        HabilitarRLS("operacion.bitacora", usando=CAMPANA_O_SISTEMA),
        HabilitarRLS("operacion.aviso", usando=CAMPANA_O_SISTEMA),
        migrations.RunSQL(
            sql="REVOKE UPDATE, DELETE, TRUNCATE ON operacion.bitacora FROM veta_app;",
            reverse_sql="GRANT UPDATE, DELETE ON operacion.bitacora TO veta_app;",
        ),
    ]
