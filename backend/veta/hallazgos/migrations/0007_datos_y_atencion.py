"""8 dic 2026: rediseño de la bandeja de hallazgos (decisiones del usuario).

- `datos`: lo que la bandeja necesita para dibujar la tarjeta de cada regla (listas y números). No entra en la
  huella; una corrida que confirma el hallazgo lo pone al día.
- `atencion`, `atencion_en` y `atencion_detalle`: la marca de los hallazgos sin regla (de persona o del paquete)
  cuando llega información nueva de su actor y tema o se retira parte de su evidencia. Sustituye a la
  caducidad por fecha, que deja de aplicarse.
- El tipo de aviso `hallazgo_atencion` (D-34) se inserta aquí para que una base existente lo tenga antes de
  que la vigilancia lo use (`cargar_catalogos` lo mantiene después).
"""

from django.db import migrations, models

AVISO = (
    "INSERT INTO oro.dom_tipo_aviso (clave, nombre, orden, activo) "
    "VALUES ('hallazgo_atencion', 'Hallazgo escrito por una persona por revisar', 21, true) "
    "ON CONFLICT (clave) DO NOTHING;"
)


class Migration(migrations.Migration):
    dependencies = [
        ("hallazgos", "0006_evidencia_demanda_ciudadana"),
        ("ingesta", "0015_estimadores_encuesta"),
        ("plataforma", "0028_documento_redes"),
    ]

    operations = [
        migrations.AddField(
            model_name="hallazgo",
            name="atencion",
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="hallazgo",
            name="atencion_detalle",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="hallazgo",
            name="atencion_en",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="hallazgo",
            name="datos",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddConstraint(
            model_name="hallazgo",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("atencion__isnull", True),
                    ("atencion__in", ["informacion_nueva", "evidencia_retirada"]),
                    _connector="OR",
                ),
                name="hallazgo_atencion_valida",
            ),
        ),
        migrations.RunSQL(AVISO, migrations.RunSQL.noop),
    ]
