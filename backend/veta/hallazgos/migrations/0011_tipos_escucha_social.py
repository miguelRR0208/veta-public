"""9 dic 2026: los tipos de hallazgo de las reglas de escucha social (D-19).

Reglas nuevas aprobadas por el usuario (propuesta *Reglas nuevas del motor de hallazgos*, dic 2026): dolor sin voz,
dolor persistente, dolor que crece, discurso contra demanda y percepción por emisor. Se insertan aquí para que una base
existente los tenga antes de la siguiente corrida del motor (`cargar_catalogos` los mantiene después).
"""

from django.db import migrations

TIPOS = (
    "INSERT INTO oro.dom_tipo_hallazgo (clave, nombre, orden, activo) VALUES "
    "('dolor_sin_voz', 'Dolor sin voz', 17, true), ('dolor_persistente', 'Dolor persistente', 18, true), ('dolor_que_crece', 'Dolor que crece', 19, true), ('discurso_contra_demanda', 'Discurso contra demanda', 20, true), ('percepcion_por_emisor', 'Percepción por emisor', 21, true) "
    "ON CONFLICT (clave) DO NOTHING;"
)


class Migration(migrations.Migration):
    dependencies = [("hallazgos", "0010_evidencia_escucha_social")]

    operations = [migrations.RunSQL(TIPOS, migrations.RunSQL.noop)]
