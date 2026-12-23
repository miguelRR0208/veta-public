"""9 dic 2026: los tipos de hallazgo de «casas que no coinciden» (R-14) y «tendencia en la misma casa» (R-15) (D-19).

Reglas aprobadas por el usuario (propuesta *Reglas nuevas del motor de hallazgos*, dic 2026). Se insertan aquí para
que una base existente los tenga antes de la siguiente corrida del motor (`cargar_catalogos` los mantiene después).
"""

from django.db import migrations

TIPOS = (
    "INSERT INTO oro.dom_tipo_hallazgo (clave, nombre, orden, activo) VALUES "
    "('casas_no_coinciden', 'Casas que no coinciden', 24, true), "
    "('tendencia_misma_casa', 'Tendencia en la misma casa', 25, true) "
    "ON CONFLICT (clave) DO NOTHING;"
)


class Migration(migrations.Migration):
    dependencies = [("hallazgos", "0012_tipos_discurso_disputa_vacio")]

    operations = [migrations.RunSQL(TIPOS, migrations.RunSQL.noop)]
