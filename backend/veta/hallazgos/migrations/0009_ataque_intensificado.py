"""8 dic 2026: el tipo de hallazgo `ataque_intensificado` (D-19).

A pedido del usuario: un contendiente que ataca al mismo blanco en una semana más que de costumbre (los mismos
parámetros que las alertas). Se inserta aquí para que una base existente lo tenga antes de la siguiente corrida del
motor (`cargar_catalogos` lo mantiene después).
"""

from django.db import migrations

TIPO = (
    "INSERT INTO oro.dom_tipo_hallazgo (clave, nombre, orden, activo) "
    "VALUES ('ataque_intensificado', 'Ataque intensificado', 16, true) "
    "ON CONFLICT (clave) DO NOTHING;"
)


class Migration(migrations.Migration):
    dependencies = [("hallazgos", "0008_cambio_de_cifra")]

    operations = [migrations.RunSQL(TIPO, migrations.RunSQL.noop)]
