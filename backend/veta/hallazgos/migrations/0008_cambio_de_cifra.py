"""8 dic 2026: el tipo de hallazgo `cambio_de_cifra` («La cifra cambió con el tiempo», D-19).

Decisión del usuario: las cifras de un actor sobre el mismo indicador que se refieren a periodos distintos no
son una inconsistencia; se presentan como una cifra que cambió con el tiempo. Se inserta aquí para que una
base existente lo tenga antes de la siguiente corrida del motor (`cargar_catalogos` lo mantiene después).
"""

from django.db import migrations

TIPO = (
    "INSERT INTO oro.dom_tipo_hallazgo (clave, nombre, orden, activo) "
    "VALUES ('cambio_de_cifra', 'La cifra cambió con el tiempo', 15, true) "
    "ON CONFLICT (clave) DO NOTHING;"
)


class Migration(migrations.Migration):
    dependencies = [("hallazgos", "0007_datos_y_atencion")]

    operations = [migrations.RunSQL(TIPO, migrations.RunSQL.noop)]
