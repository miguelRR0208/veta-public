"""E9, sesión 3: tipo de hallazgo `ataque_nuevo` (D-19), descriptivo como los de E5.

Se inserta aquí para que una base existente lo tenga antes de que la regla lo use; `cargar_catalogos` lo
mantiene después (`catalogos/dominios.csv`).
"""

from django.db import migrations

SQL = (
    "INSERT INTO oro.dom_tipo_hallazgo (clave, nombre, orden, activo) "
    "VALUES ('ataque_nuevo', 'Ataque nuevo', 12, true) ON CONFLICT (clave) DO NOTHING;"
)


class Migration(migrations.Migration):
    dependencies = [("plataforma", "0025_parametros_conversacion_e9")]

    operations = [migrations.RunSQL(sql=SQL, reverse_sql=migrations.RunSQL.noop)]
