"""Contrato de discurso 1.3 (3 dic 2026): documentos de redes sociales.

Tipo de documento `redes` (D-12) y formato `publicacion` (D-13): publicaciones públicas de grupos, que llegan
sin liga (R5). Se insertan aquí para que una base existente los tenga antes de importar un paquete 1.3;
`cargar_catalogos` los mantiene después (`catalogos/dominios.csv`).
"""

from django.db import migrations

SQL = [
    "INSERT INTO oro.dom_tipo_documento (clave, nombre, orden, activo) "
    "VALUES ('redes', 'Redes sociales', 6, true) ON CONFLICT (clave) DO NOTHING;",
    "INSERT INTO oro.dom_formato_documento (clave, nombre, orden, activo) "
    "VALUES ('publicacion', 'Publicación en redes', 7, true) ON CONFLICT (clave) DO NOTHING;",
]


class Migration(migrations.Migration):
    dependencies = [("plataforma", "0027_parametros_gira_e11")]

    operations = [migrations.RunSQL(sql=SQL, reverse_sql=migrations.RunSQL.noop)]
