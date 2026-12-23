"""9 dic 2026: los tipos de hallazgo de «le disputan su tema» (R-03) y «vacío del actor» (R-13) (D-19).

Reglas aprobadas por el usuario (propuesta *Reglas nuevas del motor de hallazgos*, dic 2026). Se insertan aquí para
que una base existente los tenga antes de la siguiente corrida del motor (`cargar_catalogos` los mantiene después).
"""

from django.db import migrations

TIPOS = (
    "INSERT INTO oro.dom_tipo_hallazgo (clave, nombre, orden, activo) VALUES "
    "('le_disputan_su_tema', 'Le disputan su tema', 22, true), ('vacio_del_actor', 'Vacío del actor', 23, true) "
    "ON CONFLICT (clave) DO NOTHING;"
)


class Migration(migrations.Migration):
    dependencies = [("hallazgos", "0011_tipos_escucha_social")]

    operations = [migrations.RunSQL(TIPOS, migrations.RunSQL.noop)]
