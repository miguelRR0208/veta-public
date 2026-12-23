"""E11, sesión 1: cobertura por actor, origen de las visitas e indicador de la demanda.

- `lectura.cobertura_municipio` pasa a una fila por campaña, actor y municipio (el candidato y cada rival con
  las mismas reglas; `es_candidato` marca la que lee la prioridad), con menciones por tipo y tema, documentos
  del municipio, visitas que solo salen en medio propio (R8) y la última visita de todo lo registrado. Es una
  tabla de lectura: se vacía (TRUNCATE no pasa por la seguridad por fila) y el recálculo la vuelve a llenar.
- `oro.evento.origen_registro` (`importado` o `persona`) y `capturado_por`: la importación del paquete solo
  sincroniza lo importado.
- `campana.indicador_demanda` (seguridad por fila forzada, RT-05).
"""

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
        ("gira", "0003_cobertura_municipio"),
        ("plataforma", "0027_parametros_gira_e11"),
    ]

    operations = [
        migrations.RunSQL(
            sql="TRUNCATE lectura.cobertura_municipio;",
            reverse_sql="TRUNCATE lectura.cobertura_municipio;",
        ),
        migrations.RemoveConstraint(model_name="coberturamunicipio", name="cobertura_municipio_unica"),
        migrations.RenameField(model_name="coberturamunicipio", old_name="menciones_candidato", new_name="menciones"),
        migrations.RemoveField(model_name="coberturamunicipio", name="menciones_rivales"),
        migrations.AddField(
            model_name="coberturamunicipio",
            name="actor",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="+",
                to="plataforma.actor",
            ),
        ),
        migrations.AlterField(
            model_name="coberturamunicipio",
            name="actor",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE, related_name="+", to="plataforma.actor"
            ),
        ),
        migrations.AddField(
            model_name="coberturamunicipio", name="es_candidato", field=models.BooleanField(default=False)
        ),
        migrations.AddField(
            model_name="coberturamunicipio",
            name="visitas_solo_medio_propio",
            field=models.IntegerField(default=0),
        ),
        migrations.AddField(
            model_name="coberturamunicipio",
            name="ultima_visita_historica",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="coberturamunicipio",
            name="ultima_visita_es_publicacion",
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="coberturamunicipio", name="menciones_por_tipo", field=models.JSONField(default=dict)
        ),
        migrations.AddField(
            model_name="coberturamunicipio", name="temas_mencion", field=models.JSONField(default=dict)
        ),
        migrations.AddField(
            model_name="coberturamunicipio", name="documentos_municipio", field=models.IntegerField(default=0)
        ),
        migrations.AlterModelOptions(
            name="coberturamunicipio", options={"ordering": ["campana", "-es_candidato", "actor", "cvegeo"]}
        ),
        migrations.AddConstraint(
            model_name="coberturamunicipio",
            constraint=models.UniqueConstraint(
                fields=("campana", "actor", "cvegeo"), name="cobertura_municipio_unica"
            ),
        ),
        migrations.AddField(
            model_name="evento",
            name="origen_registro",
            field=models.ForeignKey(
                db_column="origen_registro",
                default="importado",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="plataforma.domorigenregistro",
            ),
        ),
        migrations.AddField(
            model_name="evento", name="capturado_por", field=models.BigIntegerField(blank=True, null=True)
        ),
        migrations.CreateModel(
            name="IndicadorDemanda",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("creado_por", models.BigIntegerField(blank=True, null=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                ("actualizado_por", models.BigIntegerField(blank=True, null=True)),
                ("tema", models.TextField()),
                ("indicador", models.TextField()),
                (
                    "campana",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="+", to="plataforma.campana"
                    ),
                ),
            ],
            options={
                "verbose_name": "indicador de la demanda",
                "verbose_name_plural": "indicadores de la demanda",
                "db_table": 'campana"."indicador_demanda',
                "ordering": ["campana", "tema", "indicador"],
                "constraints": [
                    models.UniqueConstraint(fields=("campana", "tema", "indicador"), name="indicador_demanda_unico")
                ],
            },
        ),
        migrations.RunSQL(sql=_rls("campana.indicador_demanda"), reverse_sql=_sin_rls("campana.indicador_demanda")),
    ]
