"""ADR-035: la llave de campana.campana.cve_ent hacia oro.entidad la agrega territorial, dueño de la tabla
destino. Se crea NOT VALID (las filas nuevas sí se revisan) porque las entidades se siembran después de
migrar; `cargar_territorio_base` siembra las 32 y la valida.
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("territorial", "0001_catalogo_territorial"),
        ("plataforma", "0002_catalogos_y_campana"),
    ]

    operations = [
        migrations.RunSQL(
            sql=(
                "ALTER TABLE campana.campana ADD CONSTRAINT campana_cve_ent_en_oro_entidad "
                "FOREIGN KEY (cve_ent) REFERENCES oro.entidad (cve_ent) NOT VALID;"
            ),
            reverse_sql="ALTER TABLE campana.campana DROP CONSTRAINT campana_cve_ent_en_oro_entidad;",
        ),
    ]
