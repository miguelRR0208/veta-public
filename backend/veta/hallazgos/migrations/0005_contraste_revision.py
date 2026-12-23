"""E9, sesión 3: `campana.contraste_revision` (decisiones de la bandeja de posibles contrastes), con seguridad
por fila forzada (RT-05)."""

import django.db.models.deletion
from django.db import migrations, models


def _rls(tabla: str) -> str:
    return (
        f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY; ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY; "
        f"CREATE POLICY aislamiento_campana ON {tabla} USING (campana_id = ANY (campana.actuales())) "
        f"WITH CHECK (campana_id = ANY (campana.actuales()));"
    )


def _sin_rls(tabla: str) -> str:
    return (
        f"DROP POLICY IF EXISTS aislamiento_campana ON {tabla}; ALTER TABLE {tabla} NO FORCE ROW LEVEL SECURITY; "
        f"ALTER TABLE {tabla} DISABLE ROW LEVEL SECURITY;"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("hallazgos", "0004_revision_y_notas"),
        ("entorno", "0013_conversacion_e9"),
        ("plataforma", "0026_tipo_hallazgo_ataque_nuevo"),
    ]

    operations = [
        migrations.CreateModel(
            name="ContrasteRevision",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("creado_por", models.BigIntegerField(blank=True, null=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                ("actualizado_por", models.BigIntegerField(blank=True, null=True)),
                ("huella", models.TextField()),
                ("decision", models.TextField()),
                ("campana", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to="plataforma.campana")),
                ("candidato", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="plataforma.actor")),
                ("hallazgo", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="hallazgos.hallazgo")),
                ("rival", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="plataforma.actor")),
                ("tema", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="entorno.temadiscurso")),
            ],
            options={
                "verbose_name": "posible contraste revisado",
                "verbose_name_plural": "posibles contrastes",
                "db_table": 'campana"."contraste_revision',
                "ordering": ["-creado_en", "-id"],
                "constraints": [
                    models.UniqueConstraint(fields=("campana", "tema", "rival", "huella"), name="contraste_revision_unica"),
                    models.CheckConstraint(
                        condition=models.Q(models.Q(("decision", "confirmado"), ("hallazgo__isnull", False)), models.Q(("decision", "descartado"), ("hallazgo__isnull", True)), _connector="OR"),
                        name="contraste_revision_decision",
                    ),
                ],
            },
        ),
        migrations.RunSQL(sql=_rls("campana.contraste_revision"), reverse_sql=_sin_rls("campana.contraste_revision")),
    ]
